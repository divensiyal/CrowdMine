from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.connection import get_db
from app.models.contribution import Contribution
from app.models.dataset_request import DatasetRequest
from app.models.user import User
from app.schemas.contribution import (
    ContributionCreate,
    ContributionResponse
)

router = APIRouter(
    prefix="/api/contributions",
    tags=["Contributions"]
)


@router.post("/", response_model=ContributionResponse)
def create_contribution(
    contribution: ContributionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    new_contribution = Contribution(
        request_id=contribution.request_id,
        user_id=current_user.id,
        file_name=contribution.file_name,
        notes=contribution.notes
    )

    db.add(new_contribution)
    db.commit()
    db.refresh(new_contribution)

    return new_contribution


@router.get("/", response_model=list[ContributionResponse])
def get_contributions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    contributions = db.query(Contribution).filter(
        Contribution.user_id == current_user.id
    ).all()

    return contributions


@router.get("/{contribution_id}", response_model=ContributionResponse)
def get_contribution(
    contribution_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    contribution = db.query(Contribution).filter(
        Contribution.id == contribution_id
    ).first()

    # The contributor and the owner of the request it was made to may see
    # it; anyone else gets "not found", as before.
    if contribution and contribution.user_id != current_user.id:
        dataset_request = db.query(DatasetRequest).filter(
            DatasetRequest.id == contribution.request_id
        ).first()

        if not dataset_request or dataset_request.user_id != current_user.id:
            contribution = None

    if not contribution:
        raise HTTPException(
            status_code=404,
            detail="Contribution not found"
        )

    return contribution