"""Shared ownership / visibility checks used across the API routers."""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.dataset import Dataset
from app.models.dataset_access import DatasetAccess
from app.models.dataset_request import DatasetRequest
from app.models.user import User


# Requests in these states can be seen (and their schema read) by any
# signed-in user, so contributors can find and contribute to them.
PUBLIC_REQUEST_STATUSES = ("published", "closed")


def get_request_or_404(db: Session, request_id: int) -> DatasetRequest:
    request = db.query(DatasetRequest).filter(
        DatasetRequest.id == request_id
    ).first()

    if request is None:
        raise HTTPException(
            status_code=404,
            detail="Dataset request not found"
        )

    return request


def get_visible_request(
    db: Session,
    request_id: int,
    user: User,
) -> DatasetRequest:
    """Owner can always see a request; others only once it is published."""
    request = get_request_or_404(db, request_id)

    if request.user_id != user.id and (
        request.status not in PUBLIC_REQUEST_STATUSES
    ):
        # 404 rather than 403 so drafts stay private.
        raise HTTPException(
            status_code=404,
            detail="Dataset request not found"
        )

    return request


def get_owned_request(
    db: Session,
    request_id: int,
    user: User,
) -> DatasetRequest:
    request = db.query(DatasetRequest).filter(
        DatasetRequest.id == request_id,
        DatasetRequest.user_id == user.id
    ).first()

    if request is None:
        raise HTTPException(
            status_code=404,
            detail="Dataset request not found"
        )

    return request


def is_dataset_owner(db: Session, dataset: Dataset, user: User) -> bool:
    if dataset.owner_id is not None:
        return dataset.owner_id == user.id

    if dataset.request_id is not None:
        request = db.query(DatasetRequest).filter(
            DatasetRequest.id == dataset.request_id
        ).first()

        return request is not None and request.user_id == user.id

    return False


def can_view_dataset(db: Session, dataset: Dataset, user: User) -> bool:
    if dataset.visibility == "public":
        return True

    if is_dataset_owner(db, dataset, user):
        return True

    if dataset.visibility == "restricted":
        access = db.query(DatasetAccess).filter(
            DatasetAccess.dataset_id == dataset.id,
            DatasetAccess.user_id == user.id
        ).first()

        return access is not None

    return False


def get_dataset_or_404(db: Session, dataset_id: int) -> Dataset:
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()

    if dataset is None:
        raise HTTPException(
            status_code=404,
            detail="Dataset not found"
        )

    return dataset


def get_viewable_dataset(db: Session, dataset_id: int, user: User) -> Dataset:
    dataset = get_dataset_or_404(db, dataset_id)

    if not can_view_dataset(db, dataset, user):
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this dataset"
        )

    return dataset


def get_owned_dataset(
    db: Session,
    dataset_id: int,
    user: User,
    action: str = "modify",
) -> Dataset:
    dataset = get_dataset_or_404(db, dataset_id)

    if not is_dataset_owner(db, dataset, user):
        raise HTTPException(
            status_code=403,
            detail=f"Only the dataset owner can {action} this dataset"
        )

    return dataset
