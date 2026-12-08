"""The request owner's review of flagged entries.

Every row (or image) of every contribution that the automatic check
flagged is listed with its reasons. The owner removes or keeps each one,
or removes everything still pending. Decisions are stored separately;
uploaded files are never changed, so any decision can be undone. Removed
entries are left out of the clean data download and out of the data the
AI learns from for later checks.
"""

import io
import json
import mimetypes
import zipfile
from pathlib import Path, PurePosixPath

import pandas as pd
from sqlalchemy.orm import Session

from app.models.contribution import Contribution
from app.models.contribution_validation import ContributionValidation
from app.models.entry_decision import EntryDecision
from app.models.user import User
from app.services.image_archive import ImageArchive, load_image_table
from app.services.schema_validation import load_table

REMOVED = "removed"
KEPT = "kept"
DECISIONS = (REMOVED, KEPT)
FLAGGED_STATUSES = ("fail", "review")
# Row number used for problems with the whole file (a missing column, a
# file that could not be read): deciding on it covers every row.
WHOLE_FILE = 0
MAX_VALUE_LENGTH = 200


def _validations(db: Session, request_id: int) -> list[ContributionValidation]:
    return db.query(ContributionValidation).filter(
        ContributionValidation.request_id == request_id
    ).order_by(ContributionValidation.created_at).all()


def decisions_for(db: Session, request_id: int) -> dict[tuple[int, int], str]:
    return {
        (decision.contribution_id, decision.row): decision.decision
        for decision in db.query(EntryDecision).filter(EntryDecision.request_id == request_id)
    }


def removed_rows(db: Session, request_id: int) -> dict[int, set[int]]:
    # contribution id -> removed row numbers (WHOLE_FILE: all of them)
    removed = {}
    for (contribution_id, row), decision in decisions_for(db, request_id).items():
        if decision == REMOVED:
            removed.setdefault(contribution_id, set()).add(row)
    return removed


def _is_images(path: str) -> bool:
    return path.lower().endswith(".zip")


def _read_table(path: str) -> tuple[pd.DataFrame | None, str | None]:
    # The contribution's rows, and for image ZIPs the column naming images.
    if not Path(path).is_file():
        return None, None
    try:
        if _is_images(path):
            return load_image_table(path)
        return load_table(path).fillna("").astype(str), None
    except Exception:
        return None, None


def _short(value) -> str:
    text = "" if value is None else str(value)
    return text if len(text) <= MAX_VALUE_LENGTH else text[:MAX_VALUE_LENGTH] + "…"


def flagged_entries(db: Session, request_id: int) -> dict:
    decisions = decisions_for(db, request_id)
    users = dict(db.query(User.id, User.username).all())
    contributions = {
        contribution.id: contribution
        for contribution in db.query(Contribution).filter(Contribution.request_id == request_id)
    }
    entries = []

    # Newest contributions first: what most needs a look.
    for validation in reversed(_validations(db, request_id)):
        report = json.loads(validation.report)
        by_row = {}
        for finding in report.get("findings", []):
            if finding.get("status") in FLAGGED_STATUSES:
                row = finding.get("row") or WHOLE_FILE
                by_row.setdefault(row, []).append(finding)

        if not by_row:
            continue

        contribution = contributions.get(validation.contribution_id)
        table, image_column = _read_table(validation.file_path)

        # A one-row file (a single photo) is one entry: problems with the
        # file and with its only row are shown together.
        if table is not None and len(table) == 1 and WHOLE_FILE in by_row:
            by_row[1] = by_row.get(1, []) + by_row.pop(WHOLE_FILE)

        for row, findings in sorted(by_row.items()):
            values = None
            image = None
            if row != WHOLE_FILE and table is not None and row <= len(table):
                record = table.iloc[row - 1].to_dict()
                values = {str(key): _short(value) for key, value in record.items()}
                if image_column:
                    image = values.get(image_column)

            entries.append({
                "contribution_id": validation.contribution_id,
                "contributor": users.get(contribution.user_id) if contribution else None,
                "file_name": contribution.file_name if contribution else None,
                "uploaded_at": contribution.created_at if contribution else None,
                "row": row,
                "whole_file": row == WHOLE_FILE,
                "values": values,
                "image": image,
                "status": "fail" if any(f["status"] == "fail" for f in findings) else "review",
                "confirmed_by_contributor": all(f.get("confirmed_by_contributor") for f in findings),
                "findings": [
                    {key: finding.get(key) for key in (
                        "check", "status", "field", "message", "recommended_action",
                        "confirmed_by_contributor",
                    )}
                    for finding in findings
                ],
                "decision": decisions.get((validation.contribution_id, row))
                or (REMOVED if decisions.get((validation.contribution_id, WHOLE_FILE)) == REMOVED else None),
            })

    counts = {
        "total": len(entries),
        "pending": sum(entry["decision"] is None for entry in entries),
        REMOVED: sum(entry["decision"] == REMOVED for entry in entries),
        KEPT: sum(entry["decision"] == KEPT for entry in entries),
    }
    return {"request_id": request_id, "counts": counts, "entries": entries}


def set_decisions(db: Session, request_id: int, user_id: int, items: list[dict]) -> int:
    # items: {contribution_id, row, decision}; decision None undoes it.
    valid_ids = {
        validation.contribution_id for validation in _validations(db, request_id)
    }
    existing = {
        (decision.contribution_id, decision.row): decision
        for decision in db.query(EntryDecision).filter(EntryDecision.request_id == request_id)
    }
    changed = 0

    for item in items:
        key = (item["contribution_id"], item["row"])
        if item["contribution_id"] not in valid_ids:
            raise ValueError(f"Contribution {item['contribution_id']} does not belong to this request")

        current = existing.get(key)
        if item["decision"] is None:
            if current is not None:
                db.delete(current)
                existing.pop(key)
                changed += 1
        elif current is None:
            existing[key] = EntryDecision(
                contribution_id=key[0], request_id=request_id, row=key[1],
                decision=item["decision"], decided_by=user_id,
            )
            db.add(existing[key])
            changed += 1
        elif current.decision != item["decision"]:
            current.decision = item["decision"]
            current.decided_by = user_id
            changed += 1

    db.commit()
    return changed


def remove_all_pending(db: Session, request_id: int, user_id: int) -> int:
    pending = [
        {"contribution_id": entry["contribution_id"], "row": entry["row"], "decision": REMOVED}
        for entry in flagged_entries(db, request_id)["entries"]
        if entry["decision"] is None
    ]
    return set_decisions(db, request_id, user_id, pending)


def entry_image(db: Session, request_id: int, contribution_id: int, row: int) -> tuple[bytes, str] | None:
    validation = db.query(ContributionValidation).filter(
        ContributionValidation.contribution_id == contribution_id,
        ContributionValidation.request_id == request_id,
    ).first()
    if validation is None or not _is_images(validation.file_path):
        return None

    table, image_column = _read_table(validation.file_path)
    if table is None or not 1 <= row <= len(table):
        return None

    with ImageArchive(validation.file_path) as archive:
        name = archive.resolve(table.iloc[row - 1][image_column])
        if name is None:
            return None
        media_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
        return archive.read(name), media_type


def clean_data(db: Session, request_id: int) -> tuple[bytes, str, str] | None:
    # Every contribution's rows without the removed ones, with where each
    # row came from. Tables become one CSV; images become a ZIP holding
    # the kept images and a data.csv that lists them.
    removed = removed_rows(db, request_id)
    tables = []
    images = {}

    for validation in _validations(db, request_id):
        if validation.status == "invalid":
            continue
        dropped = removed.get(validation.contribution_id, set())
        if WHOLE_FILE in dropped:
            continue

        table, image_column = _read_table(validation.file_path)
        if table is None:
            continue

        keep = [index for index in range(len(table)) if index + 1 not in dropped]
        table = table.iloc[keep].copy()

        if image_column:
            with ImageArchive(validation.file_path) as archive:
                names = []
                for value in table[image_column]:
                    name = archive.resolve(value)
                    if name is None:
                        names.append("")
                        continue
                    stored = f"images/{validation.contribution_id}_{PurePosixPath(name).name}"
                    images[stored] = archive.read(name)
                    names.append(stored)
            table[image_column] = names

        table.insert(0, "source_row", [index + 1 for index in keep])
        table.insert(0, "contribution_id", validation.contribution_id)
        tables.append(table)

    if not tables:
        return None

    combined = pd.concat(tables, ignore_index=True).fillna("")
    csv_bytes = combined.to_csv(index=False).encode("utf-8")

    if not images:
        return csv_bytes, f"request_{request_id}_clean.csv", "text/csv"

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("data.csv", csv_bytes)
        for name, data in images.items():
            archive.writestr(name, data)
    return buffer.getvalue(), f"request_{request_id}_clean.zip", "application/zip"
