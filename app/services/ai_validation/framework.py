import pandas as pd

from app.services.ai_validation.base import Validator, make_finding
from app.services.ai_validation.categorical_anomaly import CategoricalAnomalyValidator
from app.services.ai_validation.datetime_anomaly import DatetimeAnomalyValidator
from app.services.ai_validation.format_anomaly import FormatAnomalyValidator
from app.services.ai_validation.image_anomaly import ImageAnomalyValidator
from app.services.ai_validation.knowledge import KnowledgeValidator
from app.services.ai_validation.numeric_anomaly import NumericAnomalyValidator
from app.services.ai_validation.profiler import profile_table
from app.services.ai_validation.text_anomaly import TextAnomalyValidator
from app.services.image_archive import load_image_table
from app.services.schema_validation import (
    load_table,
    validate_against_schema,
)


# Specialised validators are added to this list. The rest of the
# framework does not need to change when a new one is written.
REGISTERED_VALIDATORS: list[Validator] = [
    NumericAnomalyValidator(),
    CategoricalAnomalyValidator(),
    DatetimeAnomalyValidator(),
    TextAnomalyValidator(),
    ImageAnomalyValidator(),
    # Catch-all: learns a format for every column type except free text.
    FormatAnomalyValidator(),
    # Needs no earlier data, so even a single record gets an AI review.
    KnowledgeValidator(),
]

# Modalities that do not need a specialised validator, so they are not
# reported as "uncovered".
NO_SPECIALISED_CHECK_NEEDED = {"empty"}


def select_validators(
    profile: dict,
    validators: list[Validator] | None = None,
) -> dict:
    if validators is None:
        validators = REGISTERED_VALIDATORS

    selected = []
    not_applied = []
    covered_columns = set()

    for validator in validators:
        applies, reason = validator.applies_to(profile)

        entry = {
            "validator": validator.name,
            "description": validator.description,
            "reason": reason,
        }

        if applies:
            selected.append((validator, entry))
            covered_columns.update(validator.applicable_columns(profile))
        else:
            not_applied.append(entry)

    # Be explicit about which columns only received the universal
    # schema checks, instead of implying everything was AI-validated.
    uncovered = [
        {
            "column": column["column"],
            "modality": column["modality"],
            "message": (
                f"Only universal checks were applied to "
                f"{column['modality']} column '{column['column']}'; no "
                f"specialised {column['modality']} validator is available yet"
            ),
        }
        for column in profile["columns"]
        if column["modality"] not in NO_SPECIALISED_CHECK_NEEDED
        and column["column"] not in covered_columns
    ]

    return {
        "selected": selected,
        "not_applied": not_applied,
        "uncovered": uncovered,
    }


# What to do about each kind of schema rule finding.
SCHEMA_ACTIONS = {
    "column_present": "Add this column to the file",
    "column_expected": "Remove this column or check its name",
    "required": "Fill in this value",
    "type": "Enter a value of the expected type",
    "min_value": "Check that this value is within the allowed range",
    "max_value": "Check that this value is within the allowed range",
    "allowed_values": "Choose one of the allowed values",
}


def _schema_findings(schema_result: dict) -> list[dict]:
    issues = schema_result.get("file_issues", []) + schema_result.get("row_issues", [])

    return [
        make_finding(
            check=issue["check"],
            status=issue["status"],
            message=issue["message"],
            method="schema_rules",
            row=issue["row"],
            field=issue["field"],
            recommended_action=SCHEMA_ACTIONS.get(issue["check"]),
            suggestion=issue.get("suggestion"),
        )
        for issue in issues
    ]


def _invalid_rows(schema_result: dict) -> set[int]:
    return {
        issue["row"]
        for issue in schema_result.get("row_issues", [])
        if issue["status"] == "fail"
    }


def run_validation_on_table(
    table: pd.DataFrame,
    schema_fields: list[dict],
    validators: list[Validator] | None = None,
    image_archive: str | None = None,
) -> dict:
    # 1. Universal, deterministic rule checks (step 2).
    schema_result = validate_against_schema(table, schema_fields)

    # 2. Work out what kind of data each column holds. image_archive is
    # the uploaded ZIP the table's image names refer to, if there is one.
    profile = profile_table(table, schema_fields)
    profile["image_archive"] = image_archive

    # 3. Pick the specialised validators that fit this data.
    selection = select_validators(profile, validators)

    findings = _schema_findings(schema_result)
    strategies = []

    # Validators may use this, e.g. to know which rows already broke a rule.
    context = {
        "schema_fields": schema_fields,
        "schema_result": schema_result,
        "invalid_rows": _invalid_rows(schema_result),
        "image_archive": image_archive,
    }

    # 4. Run each selected validator. One validator crashing must not
    # lose the results of the others.
    for validator, entry in selection["selected"]:
        try:
            validator_findings = validator.run(table, profile, context)
            entry = {**entry, "status": "completed", "findings": len(validator_findings)}
            findings.extend(validator_findings)
        except Exception as error:
            entry = {**entry, "status": "error", "error": str(error)}

        strategies.append(entry)

    status_counts = {}
    for finding in findings:
        status_counts[finding["status"]] = status_counts.get(finding["status"], 0) + 1

    # A row with a definite failure from any check (a broken schema rule,
    # or an unreadable or missing image) is not valid. "review" findings
    # do not count against it: they are not proven errors.
    total_rows = schema_result.get("total_rows", len(table))
    valid_rows = schema_result.get("valid_rows")
    if valid_rows is not None:
        failed_rows = {f["row"] for f in findings if f["status"] == "fail" and f["row"] is not None}
        valid_rows = min(valid_rows, total_rows - len(failed_rows))

    # 5. One report, whatever mix of validators ran.
    return {
        "status": "completed",
        "summary": {
            "total_rows": total_rows,
            "valid_rows": valid_rows,
            "invalid_rows": None if valid_rows is None else total_rows - valid_rows,
            "missing_values": schema_result.get("missing_values"),
            "findings_by_status": status_counts,
        },
        "schema_validation": {
            "status": schema_result["status"],
            "reason": schema_result.get("reason"),
        },
        "profile": profile,
        "strategies": {
            "applied": strategies,
            "not_applied": selection["not_applied"],
            "uncovered_columns": selection["uncovered"],
        },
        "findings": findings,
    }


def run_validation(
    file_path: str,
    schema_fields: list[dict],
    validators: list[Validator] | None = None,
) -> dict:
    image_archive = None

    try:
        if file_path.lower().endswith(".zip"):
            table, _ = load_image_table(file_path)
            image_archive = file_path
        else:
            table = load_table(file_path)
    except (
        OSError,
        ValueError,
        UnicodeDecodeError,
        pd.errors.ParserError,
        pd.errors.EmptyDataError,
    ) as error:
        return {
            "status": "error",
            "reason": f"Could not read file as a table: {error}",
        }

    return run_validation_on_table(table, schema_fields, validators, image_archive)
