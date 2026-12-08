from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.categories import CATEGORIES, DEFAULT_CATEGORY
from app.database.connection import get_db
from app.models.contribution import Contribution
from app.models.dataset import Dataset
from app.models.dataset_request import DatasetRequest
from app.models.schema_field import SchemaField
from app.models.user import User


# Information anyone may see, logged in or not: published requests,
# public datasets and usernames. Emails, drafts and private or restricted
# datasets are never returned.
router = APIRouter(
    prefix="/api/public",
    tags=["Public Search"]
)

MAX_RESULTS = 20


def _request_card(request: DatasetRequest, owner: str | None, fields: int, contributions: int) -> dict:
    return {
        "id": request.id,
        "title": request.title,
        "description": request.description,
        "category": request.category or DEFAULT_CATEGORY,
        "target_records": request.target_records,
        "owner_username": owner,
        "field_count": fields,
        "contribution_count": contributions,
        "created_at": request.created_at,
    }


def _dataset_card(dataset: Dataset, owner: str | None) -> dict:
    return {
        "id": dataset.id,
        "title": dataset.title,
        "description": dataset.description,
        "record_count": dataset.record_count,
        "quality_score": dataset.quality_score,
        "owner_username": owner,
        "created_at": dataset.created_at,
    }


def _request_cards(db: Session, requests: list[DatasetRequest]) -> list[dict]:
    ids = [request.id for request in requests]
    owners = dict(
        db.query(User.id, User.username)
        .filter(User.id.in_({request.user_id for request in requests}))
        .all()
    )
    field_counts = dict(
        db.query(SchemaField.request_id, func.count(SchemaField.id))
        .filter(SchemaField.request_id.in_(ids)).group_by(SchemaField.request_id).all()
    )
    contribution_counts = dict(
        db.query(Contribution.request_id, func.count(Contribution.id))
        .filter(Contribution.request_id.in_(ids)).group_by(Contribution.request_id).all()
    )

    return [
        _request_card(
            request,
            owners.get(request.user_id),
            field_counts.get(request.id, 0),
            contribution_counts.get(request.id, 0),
        )
        for request in requests
    ]


def _dataset_owners(db: Session, datasets: list[Dataset]) -> dict:
    # A dataset's owner is the owner of the request it came from.
    rows = (
        db.query(DatasetRequest.id, User.username)
        .join(User, User.id == DatasetRequest.user_id)
        .filter(DatasetRequest.id.in_({d.request_id for d in datasets if d.request_id}))
        .all()
    )
    request_owner = dict(rows)
    return {dataset.id: request_owner.get(dataset.request_id) for dataset in datasets}


@router.get("/categories")
def categories(db: Session = Depends(get_db)):
    # Every category with the number of published requests in it.
    counts = dict(
        db.query(func.coalesce(DatasetRequest.category, DEFAULT_CATEGORY), func.count(DatasetRequest.id))
        .filter(DatasetRequest.status == "published")
        .group_by(func.coalesce(DatasetRequest.category, DEFAULT_CATEGORY))
        .all()
    )
    return [{"name": name, "published_requests": counts.get(name, 0)} for name in CATEGORIES]


@router.get("/search")
def search(q: str = "", db: Session = Depends(get_db)):
    # Published requests, public datasets and users matching the words.
    words = q.strip()
    if not words:
        return {"query": "", "requests": [], "datasets": [], "users": []}

    pattern = f"%{words}%"

    requests = (
        db.query(DatasetRequest)
        .filter(
            DatasetRequest.status == "published",
            or_(
                DatasetRequest.title.ilike(pattern),
                DatasetRequest.description.ilike(pattern),
                DatasetRequest.category.ilike(pattern),
            ),
        )
        .order_by(DatasetRequest.created_at.desc())
        .limit(MAX_RESULTS)
        .all()
    )

    datasets = (
        db.query(Dataset)
        .filter(
            Dataset.visibility == "public",
            or_(Dataset.title.ilike(pattern), Dataset.description.ilike(pattern)),
        )
        .order_by(Dataset.created_at.desc())
        .limit(MAX_RESULTS)
        .all()
    )
    dataset_owners = _dataset_owners(db, datasets)

    users = (
        db.query(User)
        .filter(User.username.ilike(pattern))
        .order_by(User.username)
        .limit(MAX_RESULTS)
        .all()
    )
    published_counts = dict(
        db.query(DatasetRequest.user_id, func.count(DatasetRequest.id))
        .filter(DatasetRequest.status == "published", DatasetRequest.user_id.in_([u.id for u in users]))
        .group_by(DatasetRequest.user_id)
        .all()
    )

    return {
        "query": words,
        "requests": _request_cards(db, requests),
        "datasets": [_dataset_card(d, dataset_owners.get(d.id)) for d in datasets],
        "users": [
            {
                "username": user.username,
                "joined": user.created_at,
                "published_requests": published_counts.get(user.id, 0),
            }
            for user in users
        ],
    }


@router.get("/users/{username}")
def user_profile(username: str, db: Session = Depends(get_db)):
    # A user's public profile: their published requests and the public
    # datasets made from their requests.
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    requests = (
        db.query(DatasetRequest)
        .filter(DatasetRequest.user_id == user.id, DatasetRequest.status == "published")
        .order_by(DatasetRequest.created_at.desc())
        .all()
    )

    datasets = (
        db.query(Dataset)
        .join(DatasetRequest, DatasetRequest.id == Dataset.request_id)
        .filter(DatasetRequest.user_id == user.id, Dataset.visibility == "public")
        .order_by(Dataset.created_at.desc())
        .all()
    )

    contributions = (
        db.query(func.count(Contribution.id))
        .filter(Contribution.user_id == user.id)
        .scalar()
    )

    return {
        "username": user.username,
        "joined": user.created_at,
        "contribution_count": contributions,
        "requests": _request_cards(db, requests),
        "datasets": [_dataset_card(d, user.username) for d in datasets],
    }
