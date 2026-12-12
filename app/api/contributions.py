import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.connection import get_db
from app.models.contribution import Contribution
from app.models.dataset_request import DatasetRequest
from app.models.user import User
from app.processing.pipeline import load_clean_records
from app.schemas.contribution import (
    ContributionCreate,
    ContributionResponse,
    ContributionReview,
    FormContributionCreate,
)
from app.services.contribution_service import (
    get_open_request,
    get_schema,
    process_form_records,
    store_contribution,
)
from app.services.file_upload import save_form_records


router = APIRouter(
    prefix="/api/contributions",
    tags=["Contributions"]
)

PREVIEW_ROWS = 20


def _get_contribution_for_user(
    db: Session,
    contribution_id: int,
    user: User,
):
    """Contributors see their own; requesters see those sent to them."""
    row = db.query(Contribution, DatasetRequest).join(
        DatasetRequest, DatasetRequest.id == Contribution.request_id
    ).filter(Contribution.id == contribution_id).first()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Contribution not found"
        )

    contribution, request = row

    if user.id not in (contribution.user_id, request.user_id):
        raise HTTPException(
            status_code=404,
            detail="Contribution not found"
        )

    return contribution, request


@router.post("/", response_model=ContributionResponse)
def create_contribution(
    contribution: ContributionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Record a contribution without data (kept for backwards compatibility).

    Prefer ``POST /api/uploads/`` (files) or ``POST /api/contributions/form``.
    """
    get_open_request(db, contribution.request_id)

    new_contribution = Contribution(
        request_id=contribution.request_id,
        user_id=current_user.id,
        file_name=contribution.file_name,
        notes=contribution.notes,
        status="uploaded",
    )

    db.add(new_contribution)
    db.commit()
    db.refresh(new_contribution)

    return new_contribution


@router.post("/form")
def create_form_contribution(
    payload: FormContributionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Submit records typed into the dynamic form built from the schema."""
    get_open_request(db, payload.request_id)

    file_path = save_form_records(
        payload.records,
        current_user.id,
        payload.request_id,
    )

    report, clean_records = process_form_records(
        db, payload.request_id, payload.records
    )

    count = len(payload.records)
    contribution = store_contribution(
        db,
        request_id=payload.request_id,
        user_id=current_user.id,
        file_name=f"Form entry ({count} record{'s' if count != 1 else ''})",
        file_path=file_path,
        source="form",
        report=report,
        clean_records=clean_records,
        notes=payload.notes,
    )

    return {
        "message": "Contribution submitted successfully",
        "contribution_id": contribution.id,
        "status": contribution.status,
        "validation": report,
    }


@router.get("/", response_model=list[ContributionResponse])
def get_contributions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    contributions = db.query(Contribution).filter(
        Contribution.user_id == current_user.id
    ).order_by(Contribution.id.desc()).all()

    return contributions


@router.get("/{contribution_id}")
def get_contribution(
    contribution_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    contribution, request = _get_contribution_for_user(
        db, contribution_id, current_user
    )

    contributor = db.query(User).filter(
        User.id == contribution.user_id
    ).first()

    report = None

    if contribution.validation_report:
        try:
            report = json.loads(contribution.validation_report)
        except json.JSONDecodeError:
            report = None

    preview = load_clean_records(contribution.processed_file_path)

    is_request_owner = request.user_id == current_user.id

    return {
        "id": contribution.id,
        "request_id": contribution.request_id,
        "request_title": request.title,
        "request_status": request.status,
        "user_id": contribution.user_id,
        "contributor_username": contributor.username if contributor else None,
        "file_name": contribution.file_name,
        "source": contribution.source,
        "status": contribution.status,
        "notes": contribution.notes,
        "total_records": contribution.total_records,
        "valid_records": contribution.valid_records,
        "quality_score": contribution.quality_score,
        "review_notes": contribution.review_notes,
        "created_at": contribution.created_at,
        "reviewed_at": contribution.reviewed_at,
        "is_request_owner": is_request_owner,
        "is_contributor": contribution.user_id == current_user.id,
        "can_review": (
            is_request_owner
            and contribution.status in ("validated", "accepted", "rejected")
        ),
        "report": report,
        "columns": [field["field_name"] for field in get_schema(db, request.id)],
        "preview": preview[:PREVIEW_ROWS],
    }


@router.put("/{contribution_id}/review")
def review_contribution(
    contribution_id: int,
    review: ContributionReview,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Requester accepts or rejects a validated contribution."""
    contribution, request = _get_contribution_for_user(
        db, contribution_id, current_user
    )

    if request.user_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Only the requester can review contributions"
        )

    if contribution.status not in ("validated", "accepted", "rejected"):
        raise HTTPException(
            status_code=400,
            detail="Only contributions that passed validation can be reviewed"
        )

    contribution.status = (
        "accepted" if review.decision == "accept" else "rejected"
    )
    contribution.review_notes = review.notes
    contribution.reviewed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(contribution)

    return {
        "message": f"Contribution {contribution.status}",
        "contribution_id": contribution.id,
        "status": contribution.status,
        "review_notes": contribution.review_notes,
    }


@router.delete("/{contribution_id}")
def withdraw_contribution(
    contribution_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Contributors can withdraw a contribution until it is accepted."""
    contribution, _ = _get_contribution_for_user(
        db, contribution_id, current_user
    )

    if contribution.user_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Only the contributor can withdraw a contribution"
        )

    if contribution.status == "accepted":
        raise HTTPException(
            status_code=400,
            detail="Accepted contributions cannot be withdrawn"
        )

    for path in (contribution.file_path, contribution.processed_file_path):
        if path:
            Path(path).unlink(missing_ok=True)

    db.delete(contribution)
    db.commit()

    return {
        "message": "Contribution withdrawn successfully!"
    }
