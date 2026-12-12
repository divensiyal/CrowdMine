from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.access import get_owned_request, get_visible_request
from app.core.dependencies import get_current_user
from app.database.connection import get_db
from app.models.contribution import Contribution
from app.models.dataset import Dataset
from app.models.dataset_request import DatasetRequest
from app.models.schema_field import SchemaField
from app.models.user import User
from app.processing.dataset_builder import build_records, write_dataset_file
from app.schemas.request import (
    DatasetBuildRequest,
    DatasetRequestCreate,
    DatasetRequestUpdate,
)
from app.services.request_progress import calculate_progress
from app.services.schema_validation import parse_allowed_values


router = APIRouter(
    prefix="/api/requests",
    tags=["Dataset Requests"]
)


def _serialize_field(field: SchemaField) -> dict:
    return {
        "id": field.id,
        "request_id": field.request_id,
        "field_name": field.field_name,
        "data_type": field.data_type,
        "is_required": field.is_required,
        "description": field.description,
        "min_value": field.min_value,
        "max_value": field.max_value,
        "allowed_values": parse_allowed_values(field.allowed_values),
    }


def _schema_for(db: Session, request_id: int) -> list[dict]:
    fields = db.query(SchemaField).filter(
        SchemaField.request_id == request_id
    ).order_by(SchemaField.id).all()

    return [_serialize_field(field) for field in fields]


def _latest_dataset(db: Session, request_id: int) -> Dataset | None:
    return db.query(Dataset).filter(
        Dataset.request_id == request_id
    ).order_by(Dataset.id.desc()).first()


def _serialize_request(
    db: Session,
    request: DatasetRequest,
    current_user: User,
    include_schema: bool = False,
) -> dict:
    owner = db.query(User).filter(User.id == request.user_id).first()
    dataset = _latest_dataset(db, request.id)

    data = {
        "id": request.id,
        "user_id": request.user_id,
        "owner_username": owner.username if owner else None,
        "is_owner": request.user_id == current_user.id,
        "title": request.title,
        "description": request.description,
        "target_records": request.target_records,
        "status": request.status,
        "created_at": request.created_at,
        "progress": calculate_progress(db, request),
        "dataset_id": dataset.id if dataset else None,
    }

    if include_schema:
        data["schema"] = _schema_for(db, request.id)

    return data


# ---------------------------------------------------------
# CREATE DATASET REQUEST
# ---------------------------------------------------------

@router.post("/")
def create_request(
    request: DatasetRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    new_request = DatasetRequest(
        user_id=current_user.id,
        title=request.title.strip(),
        description=request.description,
        target_records=request.target_records
    )

    db.add(new_request)
    db.commit()
    db.refresh(new_request)

    return {
        "message": "Dataset request created successfully!",
        "request_id": new_request.id,
        "title": new_request.title,
        "description": new_request.description,
        "target_records": new_request.target_records,
        "user_id": current_user.id
    }


# ---------------------------------------------------------
# GET ALL MY DATASET REQUESTS
# ---------------------------------------------------------

@router.get("/")
def get_requests(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    requests = db.query(DatasetRequest).filter(
        DatasetRequest.user_id == current_user.id
    ).order_by(DatasetRequest.id.desc()).all()

    return [
        _serialize_request(db, request, current_user)
        for request in requests
    ]


# ---------------------------------------------------------
# GET PUBLISHED REQUESTS FOR DISCOVERY
# ---------------------------------------------------------

@router.get("/discover")
def discover_requests(
    search: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(DatasetRequest).filter(
        DatasetRequest.status == "published",
        DatasetRequest.user_id != current_user.id
    )

    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            DatasetRequest.title.ilike(pattern)
            | DatasetRequest.description.ilike(pattern)
        )

    requests = query.order_by(DatasetRequest.id.desc()).all()

    return [
        _serialize_request(db, request, current_user, include_schema=True)
        for request in requests
    ]


# ---------------------------------------------------------
# GET ONE DATASET REQUEST
# (owner always; anyone signed in once it is published/closed)
# ---------------------------------------------------------

@router.get("/{request_id}")
def get_request(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    request = get_visible_request(db, request_id, current_user)

    return _serialize_request(db, request, current_user, include_schema=True)


# ---------------------------------------------------------
# UPDATE DATASET REQUEST
# ---------------------------------------------------------

@router.put("/{request_id}")
def update_request(
    request_id: int,
    request_data: DatasetRequestUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    request = get_owned_request(db, request_id, current_user)

    if request_data.title is not None:
        request.title = request_data.title.strip()

    if request_data.description is not None:
        request.description = request_data.description

    if request_data.target_records is not None:
        request.target_records = request_data.target_records

    db.commit()
    db.refresh(request)

    return {
        "message": "Dataset request updated successfully!",
        "request_id": request.id,
        "title": request.title,
        "description": request.description,
        "target_records": request.target_records,
        "status": request.status
    }


# ---------------------------------------------------------
# DELETE DATASET REQUEST
# ---------------------------------------------------------

@router.delete("/{request_id}")
def delete_request(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    request = get_owned_request(db, request_id, current_user)

    has_contributions = db.query(Contribution).filter(
        Contribution.request_id == request_id
    ).first() is not None

    if has_contributions:
        raise HTTPException(
            status_code=400,
            detail=(
                "This request already has contributions. "
                "Close it instead of deleting it."
            )
        )

    # Remove dependent rows first (foreign keys have no cascade).
    db.query(SchemaField).filter(
        SchemaField.request_id == request_id
    ).delete(synchronize_session=False)

    # Keep any datasets, but detach them from the deleted request.
    db.query(Dataset).filter(
        Dataset.request_id == request_id
    ).update({Dataset.request_id: None}, synchronize_session=False)

    db.delete(request)
    db.commit()

    return {
        "message": "Dataset request deleted successfully!"
    }


# ---------------------------------------------------------
# PUBLISH DATASET REQUEST
# ---------------------------------------------------------

@router.put("/{request_id}/publish")
def publish_request(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    request = get_owned_request(db, request_id, current_user)

    if request.status != "draft":
        raise HTTPException(
            status_code=400,
            detail="Only draft requests can be published"
        )

    field_count = db.query(SchemaField).filter(
        SchemaField.request_id == request_id
    ).count()

    if field_count == 0:
        raise HTTPException(
            status_code=400,
            detail="Add at least one schema field before publishing"
        )

    request.status = "published"

    db.commit()
    db.refresh(request)

    return {
        "message": "Dataset request published successfully!",
        "request_id": request.id,
        "status": request.status
    }


# ---------------------------------------------------------
# CLOSE DATASET REQUEST
# ---------------------------------------------------------

@router.put("/{request_id}/close")
def close_request(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    request = get_owned_request(db, request_id, current_user)

    if request.status != "published":
        raise HTTPException(
            status_code=400,
            detail="Only published requests can be closed"
        )

    request.status = "closed"

    db.commit()
    db.refresh(request)

    return {
        "message": "Dataset request closed successfully!",
        "request_id": request.id,
        "status": request.status
    }


# ---------------------------------------------------------
# PROGRESS TOWARDS THE TARGET
# ---------------------------------------------------------

@router.get("/{request_id}/progress")
def get_request_progress(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    request = get_visible_request(db, request_id, current_user)

    return calculate_progress(db, request)


# ---------------------------------------------------------
# CONTRIBUTIONS RECEIVED (requester only)
# ---------------------------------------------------------

@router.get("/{request_id}/contributions")
def get_request_contributions(
    request_id: int,
    status: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    get_owned_request(db, request_id, current_user)

    query = db.query(Contribution, User.username).join(
        User, User.id == Contribution.user_id
    ).filter(Contribution.request_id == request_id)

    if status:
        query = query.filter(Contribution.status == status)

    rows = query.order_by(Contribution.id.desc()).all()

    return [
        {
            "id": contribution.id,
            "request_id": contribution.request_id,
            "user_id": contribution.user_id,
            "contributor_username": username,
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
        }
        for contribution, username in rows
    ]


# ---------------------------------------------------------
# BUILD / REBUILD THE DATASET FROM ACCEPTED CONTRIBUTIONS
# ---------------------------------------------------------

@router.post("/{request_id}/dataset")
def build_dataset(
    request_id: int,
    options: DatasetBuildRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    request = get_owned_request(db, request_id, current_user)
    options = options or DatasetBuildRequest()

    schema = _schema_for(db, request_id)
    field_names = [field["field_name"] for field in schema]

    if options.key_columns:
        unknown = [c for c in options.key_columns if c not in field_names]

        if unknown:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown key columns: {unknown}"
            )

    accepted = db.query(Contribution).filter(
        Contribution.request_id == request_id,
        Contribution.status == "accepted"
    ).order_by(Contribution.created_at, Contribution.id).all()

    if not accepted:
        raise HTTPException(
            status_code=400,
            detail="Accept at least one contribution before building a dataset"
        )

    built = build_records(accepted, options.key_columns)

    dataset = _latest_dataset(db, request_id)
    created = dataset is None

    if created:
        dataset = Dataset(
            request_id=request_id,
            owner_id=current_user.id,
            title=options.title or request.title,
            description=options.description or request.description,
            visibility=options.visibility or "private",
        )
        db.add(dataset)
        db.flush()
    else:
        if options.title:
            dataset.title = options.title

        if options.description is not None:
            dataset.description = options.description

        if options.visibility:
            dataset.visibility = options.visibility

        if dataset.owner_id is None:
            dataset.owner_id = current_user.id

    dataset.file_path = write_dataset_file(
        request_id,
        dataset.id,
        built["records"],
        field_names,
    )
    dataset.record_count = len(built["records"])
    dataset.quality_score = built["quality_score"]
    dataset.status = "ready"
    dataset.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(dataset)

    return {
        "message": (
            "Dataset created successfully!" if created
            else "Dataset rebuilt successfully!"
        ),
        "dataset_id": dataset.id,
        "record_count": dataset.record_count,
        "quality_score": dataset.quality_score,
        "contributions_used": len(accepted),
        "contributed_records": built["contributed_records"],
        "skipped_duplicates": built["skipped_duplicates"],
        "status": dataset.status,
        "visibility": dataset.visibility,
    }
