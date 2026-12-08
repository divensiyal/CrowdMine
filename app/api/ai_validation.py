import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.connection import get_db
from app.models.contribution import Contribution
from app.models.contribution_validation import ContributionValidation
from app.models.dataset_request import DatasetRequest
from app.models.user import User
from app.services.contribution_validation import (
    UnreadableFile,
    check_records,
    status_for,
    summarise,
    validate_file_for_request,
)
from app.services import flagged_entries
from app.services.data_validation import validate_file
from app.services.file_upload import ALLOWED_EXTENSIONS, MAX_FILE_SIZE, resolve_upload_path
from app.services.image_archive import IMAGE_EXTENSIONS


router = APIRouter(
    prefix="/api/ai-validation",
    tags=["AI-Assisted Validation"]
)

MAX_RECORDS_PER_CHECK = 100

# Findings returned by a pre-check; enough for a pop-up and a short list.
MAX_PRECHECK_FINDINGS = 50


class Confirmation(BaseModel):
    # A row and field the contributor confirmed as correct, and
    # optionally which checks they saw (e.g. "numeric_anomaly").
    row: int
    field: str
    checks: list[str] = []


class ConfirmationList(BaseModel):
    confirmations: list[Confirmation] = Field(max_length=500)


def _finding_fields(finding: dict) -> set[str]:
    # "monthly_spend vs monthly_income" -> {"monthly_spend", "monthly_income"}
    parts = re.split(r" vs | by | \+ |, ", str(finding.get("field") or ""))
    return {part.strip().lower() for part in parts if part.strip()}


class EntryDecisionItem(BaseModel):
    # row 0 is the whole file; decision None undoes an earlier decision.
    contribution_id: int
    row: int = Field(ge=0)
    decision: Literal["removed", "kept"] | None


class EntryDecisionList(BaseModel):
    decisions: list[EntryDecisionItem] = Field(min_length=1, max_length=5000)


class RecordCheck(BaseModel):
    request_id: int
    # Each record maps field names to the values typed so far.
    records: list[dict] = Field(min_length=1, max_length=MAX_RECORDS_PER_CHECK)


def _get_request(db: Session, request_id: int) -> DatasetRequest:
    dataset_request = db.query(DatasetRequest).filter(
        DatasetRequest.id == request_id
    ).first()

    if not dataset_request:
        raise HTTPException(
            status_code=404,
            detail="Dataset request not found"
        )

    return dataset_request


@router.post("/")
def ai_validate_file(
    request_id: int,
    file_path: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Re-runs the check on a stored upload. Uploads are also checked
    # automatically; see GET /contributions/{contribution_id}.
    _get_request(db, request_id)

    path = resolve_upload_path(
        file_path,
        current_user,
        db,
        request_id=request_id,
    )

    try:
        report = validate_file_for_request(db, request_id, str(path))
    except UnreadableFile as error:
        raise HTTPException(status_code=400, detail=str(error))

    return {
        "request_id": request_id,
        "file_path": file_path,
        **report,
    }


@router.post("/check-records")
def check_records_while_entering(
    check: RecordCheck,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Called while a contributor types records, before submitting them.
    # The records are compared with the data already collected for the
    # request; nothing is saved.
    _get_request(db, check.request_id)

    return check_records(db, check.request_id, check.records)


@router.post("/precheck")
def precheck_file(
    request_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Called the moment a contributor chooses a file, before they press
    # upload. The file is checked exactly as an upload would be, but
    # nothing is saved. A single image is checked as a one-image ZIP,
    # against the images already collected for the request.
    _get_request(db, request_id)

    name = file.filename or ""
    extension = Path(name).suffix.lower()
    is_image = extension in IMAGE_EXTENSIONS

    if extension not in ALLOWED_EXTENSIONS and not is_image:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {extension or 'none'}")

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f"contribution{extension}"
        with path.open("wb") as output:
            shutil.copyfileobj(file.file, output, length=1024 * 1024)

        if path.stat().st_size > MAX_FILE_SIZE:
            raise HTTPException(status_code=413, detail="File size exceeds 50 MB limit")

        if is_image:
            archive = Path(folder) / "contribution.zip"
            with zipfile.ZipFile(archive, "w") as zipped:
                zipped.write(path, arcname=Path(name).name)
            path = archive

        basic = validate_file(str(path))
        if not basic["valid"]:
            return {
                "file_name": name,
                "status": "invalid",
                "errors": basic["errors"],
                "findings": [],
            }

        try:
            report = validate_file_for_request(db, request_id, str(path))
        except UnreadableFile as error:
            return {"file_name": name, "status": "invalid", "errors": [str(error)], "findings": []}

    flagged = [
        finding for finding in report["findings"]
        if finding["status"] in ("fail", "review")
    ]
    flagged.sort(key=lambda finding: finding["status"] != "fail")

    summary = summarise(report)
    summary.pop("top_findings", None)

    return {
        "file_name": name,
        "status": status_for(report),
        "summary": summary,
        "findings": flagged[:MAX_PRECHECK_FINDINGS],
        "findings_total": len(flagged),
    }


@router.get("/contributions/{contribution_id}")
def get_contribution_report(
    contribution_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    contribution = db.query(Contribution).filter(
        Contribution.id == contribution_id
    ).first()

    if not contribution:
        raise HTTPException(status_code=404, detail="Contribution not found")

    dataset_request = _get_request(db, contribution.request_id)

    # The contributor and the request owner may both see the report.
    if current_user.id not in (contribution.user_id, dataset_request.user_id):
        raise HTTPException(status_code=403, detail="You do not have access to this contribution")

    validation = db.query(ContributionValidation).filter(
        ContributionValidation.contribution_id == contribution_id
    ).first()

    if not validation:
        raise HTTPException(
            status_code=404,
            detail="This contribution has no AI validation report"
        )

    return {
        "contribution_id": contribution_id,
        "request_id": contribution.request_id,
        "status": validation.status,
        "checked_at": validation.created_at,
        "report": json.loads(validation.report),
    }


@router.post("/contributions/{contribution_id}/confirmations")
def confirm_findings(
    contribution_id: int,
    body: ConfirmationList,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # The contributor confirms that unusual values are correct ("yes, my
    # income really is 999999"). Only "review" findings can be confirmed;
    # a broken rule cannot. The requester then sees these findings marked
    # "confirmed by contributor" in the report.
    contribution = db.query(Contribution).filter(Contribution.id == contribution_id).first()
    if not contribution:
        raise HTTPException(status_code=404, detail="Contribution not found")
    if contribution.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the contributor can confirm their values")

    validation = db.query(ContributionValidation).filter(
        ContributionValidation.contribution_id == contribution_id
    ).first()
    if not validation:
        raise HTTPException(status_code=404, detail="This contribution has no AI validation report")

    report = json.loads(validation.report)
    summary = json.loads(validation.summary)
    confirmed = 0

    def matches(finding: dict) -> bool:
        if finding.get("status") != "review" or finding.get("confirmed_by_contributor"):
            return False
        for item in body.confirmations:
            if (
                finding.get("row") == item.row
                and item.field.strip().lower() in _finding_fields(finding)
                and (not item.checks or finding.get("check") in item.checks)
            ):
                return True
        return False

    for finding in report.get("findings", []):
        if matches(finding):
            finding["confirmed_by_contributor"] = True
            confirmed += 1

    for finding in summary.get("top_findings", []):
        if matches(finding):
            finding["confirmed_by_contributor"] = True

    # Kept in both summaries: the review queue reads the stored summary,
    # the full report page reads the report's own.
    summary["confirmed_findings"] = summary.get("confirmed_findings", 0) + confirmed
    if isinstance(report.get("summary"), dict):
        report["summary"]["confirmed_findings"] = report["summary"].get("confirmed_findings", 0) + confirmed
    validation.report = json.dumps(report)
    validation.summary = json.dumps(summary)
    db.commit()

    return {"contribution_id": contribution_id, "confirmed": confirmed}


@router.get("/requests/{request_id}/contributions")
def list_request_contributions(
    request_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # The request owner's review queue: every contribution with its
    # automatic check status, those needing attention first.
    dataset_request = _get_request(db, request_id)

    if dataset_request.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the request owner can list its contributions")

    contributions = db.query(Contribution).filter(
        Contribution.request_id == request_id
    ).all()

    validations = {
        validation.contribution_id: validation
        for validation in db.query(ContributionValidation).filter(
            ContributionValidation.request_id == request_id
        ).all()
    }

    order = {"invalid": 0, "needs_review": 1, "uploaded": 2, "validated": 3}
    items = []

    for contribution in contributions:
        validation = validations.get(contribution.id)
        items.append({
            "contribution_id": contribution.id,
            "user_id": contribution.user_id,
            "file_name": contribution.file_name,
            "status": contribution.status,
            "summary": json.loads(validation.summary) if validation else None,
        })

    items.sort(key=lambda item: (order.get(item["status"], 4), item["contribution_id"]))

    return {"request_id": request_id, "contributions": items}


def _owned_request(db: Session, request_id: int, current_user: User) -> DatasetRequest:
    dataset_request = _get_request(db, request_id)
    if dataset_request.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the request owner can review its entries")
    return dataset_request


@router.get("/requests/{request_id}/flagged")
def list_flagged_entries(
    request_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Every flagged row or image across the request's contributions, with
    # its reasons and the owner's decision (None while pending).
    _owned_request(db, request_id, current_user)
    return flagged_entries.flagged_entries(db, request_id)


@router.post("/requests/{request_id}/flagged/decisions")
def decide_flagged_entries(
    request_id: int,
    body: EntryDecisionList,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _owned_request(db, request_id, current_user)
    try:
        changed = flagged_entries.set_decisions(
            db, request_id, current_user.id, [item.model_dump() for item in body.decisions]
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    return {"changed": changed, "counts": flagged_entries.flagged_entries(db, request_id)["counts"]}


@router.post("/requests/{request_id}/flagged/remove-all")
def remove_all_flagged_entries(
    request_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Removes every flagged entry still pending; kept ones stay kept.
    _owned_request(db, request_id, current_user)
    removed = flagged_entries.remove_all_pending(db, request_id, current_user.id)
    return {"removed": removed, "counts": flagged_entries.flagged_entries(db, request_id)["counts"]}


@router.get("/requests/{request_id}/flagged/{contribution_id}/{row}/image")
def flagged_entry_image(
    request_id: int,
    contribution_id: int,
    row: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _owned_request(db, request_id, current_user)
    image = flagged_entries.entry_image(db, request_id, contribution_id, row)
    if image is None:
        raise HTTPException(status_code=404, detail="Image not found")
    data, media_type = image
    return Response(content=data, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/requests/{request_id}/clean-data")
def download_clean_data(
    request_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # All contributed rows except the removed ones: a CSV, or for images a
    # ZIP with the kept images and a data.csv listing them.
    _owned_request(db, request_id, current_user)
    result = flagged_entries.clean_data(db, request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="There is no contributed data to download yet")
    data, file_name, media_type = result
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )
