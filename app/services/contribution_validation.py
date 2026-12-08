import json
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import pandas as pd
from sqlalchemy.orm import Session

from app.models.contribution import Contribution
from app.models.contribution_validation import ContributionValidation
from app.models.dataset_request import DatasetRequest
from app.services.ai_validation import image_subject
from app.services.ai_validation.base import make_finding
from app.services.ai_validation.framework import run_validation_on_table
from app.services.ai_validation.numeric_anomaly import MIN_ROWS
from app.services.data_quality import calculate_quality
from app.services.flagged_entries import WHOLE_FILE, removed_rows
from app.services.duplicate_detection import detect_duplicates
from app.services.image_archive import ImageArchive, load_image_table
from app.services.schema_validation import load_schema_fields, load_table


# Contribution statuses set by the automatic check.
VALIDATED = "validated"        # nothing flagged
NEEDS_REVIEW = "needs_review"  # at least one fail or review finding
INVALID = "invalid"            # the file could not be read at all
NOT_CHECKED = "uploaded"       # the AI check itself crashed

# Earlier data used as the reference when checking typed-in records. The
# most recent rows are kept so large requests stay fast.
MAX_REFERENCE_ROWS = 5000

# Other requests' files read when looking for similar fields.
MAX_SIMILAR_FILES = 30

# Findings shown in the upload response; the full list is saved.
PREVIEW_FINDINGS = 10

# Earlier images used as the reference when checking a few new images.
MAX_REFERENCE_IMAGES = 300


class UnreadableFile(ValueError):
    pass


def _json_default(value):
    # numpy numbers and booleans have .item(); anything else as text.
    return value.item() if hasattr(value, "item") else str(value)


def to_json(value) -> str:
    return json.dumps(value, default=_json_default)


def _quality(report: dict, table: pd.DataFrame) -> dict:
    summary = report["summary"]

    if summary["valid_rows"] is None:
        return {
            "status": "skipped",
            "reason": "Quality score needs a schema to count valid rows",
        }

    duplicates = detect_duplicates(table.to_dict(orient="records"))

    return {
        "status": "completed",
        "duplicate_records": duplicates["duplicate_records"],
        **calculate_quality(
            summary["total_rows"],
            summary["valid_rows"],
            summary["missing_values"],
            duplicates["duplicate_records"],
        ),
    }


def _load(path: str) -> tuple[pd.DataFrame, str | None]:
    # A ZIP holds images (and optionally a CSV of their details); anything
    # else is read as a table. Returns the table and the image archive.
    try:
        if Path(path).suffix.lower() == ".zip":
            table, _ = load_image_table(path)
            return table, path
        return load_table(path), None
    except Exception as error:
        raise UnreadableFile(f"Could not read file as a table: {error}") from error


def _validate_with_reference(
    table: pd.DataFrame,
    schema_fields: list[dict],
    reference: pd.DataFrame,
) -> dict:
    # A file too small to learn "normal" from (such as a few typed-in
    # records) is checked like records being entered: the schema rules on
    # the file itself, and the AI checks on the earlier data plus the
    # file, keeping only the findings for the file's own rows.
    report = run_validation_on_table(table, schema_fields)
    combined = pd.concat([reference, table], ignore_index=True).fillna("").astype(str)
    combined_report = run_validation_on_table(combined, schema_fields)

    offset = len(reference)
    ai_findings = [
        {**finding, "row": finding["row"] - offset}
        for finding in combined_report["findings"]
        if finding["method"] != "schema_rules"
        and finding["row"] is not None
        and finding["row"] > offset
    ]

    # Rules from the file on its own; AI findings from the combined run
    # (the file-only run's AI findings would repeat them).
    rule_findings = [f for f in report["findings"] if f["method"] == "schema_rules"]
    findings = rule_findings + ai_findings
    counts = {}
    for finding in findings:
        counts[finding["status"]] = counts.get(finding["status"], 0) + 1

    return {
        **report,
        "summary": {**report["summary"], "findings_by_status": counts},
        "strategies": combined_report["strategies"],
        "findings": findings,
        "reference_rows": offset,
    }


def reference_image_archives(db: Session, request_id: int) -> list[tuple[str, set[str]]]:
    # Earlier image ZIPs contributed to the same request, newest first,
    # each with the images the request owner removed (never learned from).
    validations = db.query(ContributionValidation).filter(
        ContributionValidation.request_id == request_id,
        ContributionValidation.status.in_([VALIDATED, NEEDS_REVIEW]),
    ).order_by(ContributionValidation.created_at.desc()).all()
    removed = removed_rows(db, request_id)
    archives = []

    for validation in validations:
        path = validation.file_path
        if not path.lower().endswith(".zip") or not Path(path).is_file():
            continue
        dropped = removed.get(validation.contribution_id, set())
        if WHOLE_FILE in dropped:
            continue

        excluded = set()
        if dropped:
            try:
                table, column = load_image_table(path)
                with ImageArchive(path) as archive:
                    excluded = {
                        archive.resolve(table.iloc[row - 1][column])
                        for row in dropped if 1 <= row <= len(table)
                    } - {None}
            except Exception:
                continue
        archives.append((path, excluded))

    return archives


def _validate_images_with_reference(
    table: pd.DataFrame,
    schema_fields: list[dict],
    path: str,
    reference_archives: list[tuple[str, set[str]]],
) -> dict | None:
    # A few images cannot be compared with each other, so they are
    # checked together with images collected earlier for the request:
    # one temporary ZIP holds the earlier images first and the new ones
    # last, and only the findings for the new images are kept. Returns
    # None when there are too few earlier images.
    report = run_validation_on_table(table, schema_fields)

    with ImageArchive(path) as new_archive:
        image_column = next(
            (column for column in table.columns if table[column].map(new_archive.resolve).notna().any()),
            None,
        )
        new_names = list(new_archive.images)
        new_rows = {}
        missing = []
        if image_column is not None:
            for index, reference in enumerate(table[image_column]):
                name = new_archive.resolve(reference)
                if name is not None:
                    new_rows.setdefault(name, index + 1)
                elif str(reference).strip():
                    missing.append(make_finding(
                        check="image_missing", status="fail", method="image_anomaly",
                        row=index + 1, field=image_column,
                        message=f"{image_column}='{reference}' is not in the uploaded ZIP",
                        recommended_action="Add the image to the ZIP or correct its name",
                    ))

        with tempfile.TemporaryDirectory() as folder:
            combined_path = str(Path(folder) / "combined.zip")
            reference_count = 0

            with zipfile.ZipFile(combined_path, "w") as combined:
                for archive_number, (archive_path, excluded) in enumerate(reference_archives):
                    with ImageArchive(archive_path) as earlier:
                        for name in earlier.images:
                            if reference_count >= MAX_REFERENCE_IMAGES:
                                break
                            if name in excluded:
                                continue
                            combined.writestr(f"ref{archive_number}/{name}", earlier.read(name))
                            reference_count += 1

                for name in new_names:
                    combined.writestr(f"new/{name}", new_archive.read(name))

            if reference_count < MIN_ROWS:
                return None

            combined_table, _ = load_image_table(combined_path)
            combined_report = run_validation_on_table(
                combined_table, [], image_archive=combined_path
            )

    image_findings = []
    for finding in combined_report["findings"]:
        if finding["method"] != "image_anomaly" or finding["row"] is None:
            continue
        name = str(combined_table.iloc[finding["row"] - 1]["image"])
        if not name.startswith("new/"):
            continue
        original = str(PurePosixPath(*PurePosixPath(name).parts[1:]))
        row = new_rows.get(original, len(table) + 1 + new_names.index(original))
        image_findings.append({
            **finding,
            "row": row,
            "message": finding["message"].replace(f"'{name}'", f"'{original}'"),
        })

    findings = report["findings"] + missing + image_findings
    counts = {}
    for finding in findings:
        counts[finding["status"]] = counts.get(finding["status"], 0) + 1

    return {
        **report,
        "summary": {**report["summary"], "findings_by_status": counts},
        "strategies": combined_report["strategies"],
        "findings": findings,
        "reference_images": reference_count,
    }


SUBJECT_CHECK_DESCRIPTION = (
    "CLIP image understanding (trained on about 400 million internet images "
    "with captions): checks that each new image shows what the request asks for"
)


def _image_subject_check(db: Session, request_id: int, table: pd.DataFrame,
                         archive_path: str, schema_fields: list[dict], report: dict) -> dict:
    # Does each new image show what the request asks for ("Photos of
    # mugs")? Only the uploaded images are checked, never earlier ones.
    # Where the subject could be checked, it replaces the "looks unlike the
    # other images" colour comparison: the content is what matters.
    dataset_request = db.query(DatasetRequest).filter(DatasetRequest.id == request_id).first()
    image_fields = [
        field for field in schema_fields
        if str(field.get("data_type", "")).strip().lower() == "image"
    ]
    subjects = image_subject.subjects_from_request(
        dataset_request.title if dataset_request else None,
        dataset_request.description if dataset_request else None,
        [field.get("description") or "" for field in image_fields],
    )
    entry = {"validator": "image_subject", "description": SUBJECT_CHECK_DESCRIPTION}
    strategies = report.setdefault("strategies", {})

    if not subjects:
        reason = (
            "The request does not say what the images should show; describe it "
            "as, for example, 'Photos of mugs' in the request or the image field"
        )
    elif not image_subject.model_available():
        reason = "The CLIP model is not installed (run: python -m evaluation.download_clip)"
    else:
        reason = None

    if reason:
        strategies.setdefault("not_applied", []).append({**entry, "reason": reason})
        return report

    images = []
    with ImageArchive(archive_path) as archive:
        column = next(
            (name for name in table.columns if table[name].map(archive.resolve).notna().any()),
            None,
        )
        if column is not None:
            for index, value in enumerate(table[column]):
                name = archive.resolve(value)
                if name is not None:
                    images.append((index + 1, column, str(value), archive.read(name)))

    try:
        findings, checked_rows = image_subject.subject_findings(images, subjects)
    except Exception as error:
        strategies.setdefault("applied", []).append({**entry, "reason": "", "status": "error", "error": str(error)})
        return report

    kept = [
        finding for finding in report["findings"]
        if not (finding["check"] == "image_unusual_content" and finding["row"] in checked_rows)
    ]
    # Listed first: whether the image shows the right thing is the
    # headline, before any detail about how it looks.
    all_findings = findings + kept
    counts = {}
    for finding in all_findings:
        counts[finding["status"]] = counts.get(finding["status"], 0) + 1

    summary = {**report["summary"], "findings_by_status": counts}
    if summary.get("valid_rows") is not None:
        failed = {f["row"] for f in all_findings if f["status"] == "fail" and f["row"] is not None}
        summary["valid_rows"] = min(summary["valid_rows"], summary["total_rows"] - len(failed))
        summary["invalid_rows"] = summary["total_rows"] - summary["valid_rows"]

    strategies.setdefault("applied", []).append({
        **entry,
        "reason": f"Images should show: {', '.join(subjects)}",
        "status": "completed",
        "findings": len(findings),
    })

    return {**report, "summary": summary, "findings": all_findings, "image_subjects": subjects}


def _explain_missing_image_details(report: dict, schema_fields: list[dict]) -> None:
    # Images alone cannot carry a request's other fields (a label, a
    # price…). Say how to provide them instead of only "column missing".
    missing = [
        finding["field"] for finding in report["findings"]
        if finding["check"] == "column_present" and finding["status"] == "fail"
    ]
    if not missing:
        return

    names = " and ".join(f"'{name}'" for name in missing)
    action = (
        f"Upload a ZIP with your images and one CSV listing each image's file "
        f"name with its {names}"
    )
    for finding in report["findings"]:
        if finding["check"] == "column_present" and finding["field"] in missing:
            finding["message"] = (
                f"This request also needs '{finding['field']}' for each image, "
                "which a picture alone cannot provide"
            )
            finding["recommended_action"] = action


def validate_file_for_request(db: Session, request_id: int, path: str) -> dict:
    table, image_archive = _load(path)
    schema_fields = load_schema_fields(db, request_id)

    report = None

    if image_archive is None and len(table) < MIN_ROWS:
        field_names = [field["field_name"] for field in schema_fields] or list(table.columns)
        reference, source = learning_reference(db, request_id, field_names)
        if source != "none":
            report = _validate_with_reference(table, schema_fields, reference)
            report["reference_source"] = source

    if image_archive is not None and len(table) < MIN_ROWS:
        archives = reference_image_archives(db, request_id)
        if archives:
            report = _validate_images_with_reference(table, schema_fields, path, archives)

    if report is None:
        report = run_validation_on_table(table, schema_fields, image_archive=image_archive)

    if image_archive is not None:
        report = _image_subject_check(db, request_id, table, image_archive, schema_fields, report)
        _explain_missing_image_details(report, schema_fields)

    return {
        "schema_fields_used": len(schema_fields),
        **report,
        "quality": _quality(report, table),
    }


def status_for(report: dict) -> str:
    counts = report["summary"]["findings_by_status"]
    flagged = counts.get("fail", 0) + counts.get("review", 0)
    return NEEDS_REVIEW if flagged else VALIDATED


def summarise(report: dict) -> dict:
    flagged = [
        finding for finding in report["findings"]
        if finding["status"] in ("fail", "review")
    ]
    flagged.sort(key=lambda finding: finding["status"] != "fail")

    return {
        **report["summary"],
        "flagged_rows": len({f["row"] for f in flagged if f["row"] is not None}),
        "quality_score": report["quality"].get("quality_score"),
        "validators_applied": [item["validator"] for item in report["strategies"]["applied"]],
        # Set when a small file was checked against earlier contributions.
        "reference_rows": report.get("reference_rows"),
        "reference_images": report.get("reference_images"),
        "reference_source": report.get("reference_source"),
        "top_findings": flagged[:PREVIEW_FINDINGS],
    }


def check_uploaded_contribution(db: Session, contribution: Contribution, path: str) -> dict:
    # Runs automatically after an upload. Saves the report and sets the
    # contribution's status; never raises, so an upload is never lost
    # because the check failed.
    try:
        report = validate_file_for_request(db, contribution.request_id, path)
        status = status_for(report)
    except UnreadableFile as error:
        report = {"status": "error", "reason": str(error)}
        status = INVALID
    except Exception as error:
        contribution.status = NOT_CHECKED
        db.commit()
        return {"status": NOT_CHECKED, "reason": f"AI validation failed: {error}"}

    summary = summarise(report) if status != INVALID else {"reason": report["reason"]}

    contribution.status = status
    db.add(ContributionValidation(
        contribution_id=contribution.id,
        request_id=contribution.request_id,
        file_path=path,
        status=status,
        summary=to_json(summary),
        report=to_json(report),
    ))
    db.commit()

    return {"status": status, **summary}


def reference_table(db: Session, request_id: int) -> pd.DataFrame:
    # Earlier tabular contributions to the same request that could be read,
    # newest first, as the data typed-in records are compared against.
    # Image ZIPs count with the details in their CSV (a photo's breed and
    # weight); the image names themselves are not compared. Rows the
    # request owner removed are left out.
    validations = db.query(ContributionValidation).filter(
        ContributionValidation.request_id == request_id,
        ContributionValidation.status.in_([VALIDATED, NEEDS_REVIEW]),
    ).order_by(ContributionValidation.created_at.desc()).all()
    removed = removed_rows(db, request_id)

    tables = []
    rows = 0

    for validation in validations:
        if not Path(validation.file_path).is_file():
            continue
        dropped = removed.get(validation.contribution_id, set())
        if WHOLE_FILE in dropped:
            continue
        try:
            if validation.file_path.lower().endswith(".zip"):
                table, image_column = load_image_table(validation.file_path)
                table = table.drop(columns=[image_column])
                if table.empty or len(table.columns) == 0:
                    continue
            else:
                table = load_table(validation.file_path)
        except Exception:
            continue
        if dropped:
            table = table.drop(index=[row - 1 for row in dropped if 1 <= row <= len(table)])

        tables.append(table)
        rows += len(table)
        if rows >= MAX_REFERENCE_ROWS:
            break

    if not tables:
        return pd.DataFrame()

    combined = pd.concat(tables, ignore_index=True).fillna("").astype(str)
    return combined.head(MAX_REFERENCE_ROWS)


def _normalise_name(name) -> str:
    return " ".join(str(name).strip().lower().replace("_", " ").replace("-", " ").split())


def similar_requests_table(db: Session, request_id: int, field_names: list[str]) -> pd.DataFrame:
    # Rows from OTHER requests' contributions that share field names with
    # this one (another survey that also collected "age" and "gender").
    # Only the matching columns are kept, renamed to this request's names.
    wanted = {_normalise_name(name): name for name in field_names}
    if not wanted:
        return pd.DataFrame()

    validations = db.query(ContributionValidation).filter(
        ContributionValidation.request_id != request_id,
        ContributionValidation.status.in_([VALIDATED, NEEDS_REVIEW]),
    ).order_by(ContributionValidation.created_at.desc()).limit(MAX_SIMILAR_FILES * 3).all()

    tables = []
    rows = 0
    files = 0
    removed = {}

    for validation in validations:
        if files >= MAX_SIMILAR_FILES or rows >= MAX_REFERENCE_ROWS:
            break
        if validation.file_path.lower().endswith(".zip") or not Path(validation.file_path).is_file():
            continue
        # Rows removed by that request's owner are not learned from.
        if validation.request_id not in removed:
            removed[validation.request_id] = removed_rows(db, validation.request_id)
        dropped = removed[validation.request_id].get(validation.contribution_id, set())
        if WHOLE_FILE in dropped:
            continue
        try:
            table = load_table(validation.file_path)
        except Exception:
            continue
        if dropped:
            table = table.drop(index=[row - 1 for row in dropped if 1 <= row <= len(table)])

        matching = {
            column: wanted[_normalise_name(column)]
            for column in table.columns
            if _normalise_name(column) in wanted
        }
        if not matching:
            continue

        tables.append(table[list(matching)].rename(columns=matching))
        rows += len(table)
        files += 1

    if not tables:
        return pd.DataFrame()

    combined = pd.concat(tables, ignore_index=True).fillna("").astype(str)
    return combined.head(MAX_REFERENCE_ROWS)


def learning_reference(db: Session, request_id: int, field_names: list[str]) -> tuple[pd.DataFrame, str]:
    # The data a few new rows are compared with, in order of preference:
    #   "request"          - this request's own earlier rows (20 or more)
    #   "similar_requests" - its rows plus matching fields from other
    #                        requests, when it has fewer than 20
    #   "none"             - nothing to learn from yet; only the schema
    #                        rules and the built-in knowledge check them
    own = reference_table(db, request_id)
    if len(own) >= MIN_ROWS:
        return own, "request"

    similar = similar_requests_table(db, request_id, field_names)
    combined = pd.concat([own, similar], ignore_index=True).fillna("").astype(str)
    if len(combined) >= MIN_ROWS:
        return combined, "similar_requests"

    return pd.DataFrame(), "none"


def reference_note(source: str, rows: int, own_rows: int = 0) -> str:
    if source == "request":
        return f"Compared with {rows} rows already collected for this request."
    if source == "similar_requests":
        return (
            f"This request has fewer than {MIN_ROWS} earlier rows, so the AI compared "
            f"these records with {rows} rows of the same fields from other requests."
        )
    return (
        "No earlier data to learn from yet, so these records were checked by the "
        "schema rules and CrowdMine's built-in knowledge (a pre-trained English "
        "language model and common-sense ranges and formats)."
    )


def check_records(db: Session, request_id: int, records: list[dict]) -> dict:
    # Checks records while they are being entered, before they are
    # submitted. A single record has nothing to learn "normal" from, so it
    # is checked together with the request's earlier contributions and
    # only the findings for the new records are returned.
    schema_fields = load_schema_fields(db, request_id)
    field_names = [field["field_name"] for field in schema_fields] or sorted(
        {key for record in records for key in record}
    )
    reference, source = learning_reference(db, request_id, field_names)

    new = pd.DataFrame(
        [{key: "" if value is None else str(value) for key, value in record.items()} for record in records]
    )
    table = pd.concat([reference, new], ignore_index=True).fillna("").astype(str)
    first_new_row = len(reference) + 1

    # The schema rules check only the new records (borrowed reference rows
    # may not follow this request's rules, and their issues must not crowd
    # out the new records' ones). The AI checks run on reference + new.
    rules_report = run_validation_on_table(new, schema_fields, validators=[])
    # A photo's file name says nothing about the data; photos are checked
    # on their own when chosen.
    image_fields = {
        field["field_name"] for field in schema_fields
        if str(field.get("data_type", "")).strip().lower() == "image"
    }
    report = run_validation_on_table(
        table.drop(columns=[name for name in image_fields if name in table.columns]),
        [field for field in schema_fields if field["field_name"] not in image_fields],
    )

    def as_record(finding, row):
        # "record" numbers the submitted records from 1; the internal row
        # number (after the reference rows) means nothing to the caller.
        return {"record": row, **{k: v for k, v in finding.items() if k != "row"}}

    findings = [
        as_record(finding, finding["row"])
        for finding in rules_report["findings"]
        if finding["row"] is not None
    ]
    for finding in report["findings"]:
        if finding["method"] == "schema_rules" or finding["row"] is None or finding["row"] < first_new_row:
            continue
        findings.append(as_record(finding, finding["row"] - first_new_row + 1))

    schema_names = {field["field_name"].strip().lower() for field in schema_fields}
    for number, record in enumerate(records, start=1):
        for key in record:
            if schema_names and str(key).strip().lower() not in schema_names:
                findings.append({
                    "record": number, "field": key, "check": "unknown_field",
                    "status": "warning", "message": f"'{key}' is not a field of this request",
                    "method": "schema_rules", "score": None, "score_type": None,
                    "recommended_action": "Remove the field or check its name",
                })

    def worst(statuses):
        return "fail" if "fail" in statuses else "review" if "review" in statuses else "ok"

    # One status per record, so a form can mark the record being typed.
    per_record = [
        {
            "record": number,
            "status": worst({f["status"] for f in findings if f["record"] == number}),
        }
        for number in range(1, len(records) + 1)
    ]

    result = {
        "request_id": request_id,
        "records_checked": len(records),
        "reference_rows": len(reference),
        "status": worst({finding["status"] for finding in findings}),
        "records": per_record,
        "findings": findings,
        "validators_applied": [item["validator"] for item in report["strategies"]["applied"]],
    }

    result["reference_source"] = source
    if source != "request":
        result["note"] = reference_note(source, len(reference))

    return result
