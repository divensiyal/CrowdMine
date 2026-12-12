import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.access import (
    can_view_dataset,
    get_owned_dataset,
    get_viewable_dataset,
    is_dataset_owner,
)
from app.core.dependencies import get_current_user
from app.database.connection import get_db
from app.models.dataset import Dataset
from app.models.dataset_access import DatasetAccess
from app.models.dataset_request import DatasetRequest
from app.models.user import User
from app.processing.dataset_builder import load_dataset, to_frame
from app.schemas.dataset import (
    DatasetAccessCreate,
    DatasetCreate,
    DatasetUpdate,
)


router = APIRouter(
    prefix="/api/datasets",
    tags=["Datasets"]
)


def _serialize_dataset(db: Session, dataset: Dataset, user: User) -> dict:
    owner = None

    if dataset.owner_id is not None:
        owner = db.query(User).filter(User.id == dataset.owner_id).first()

    return {
        "id": dataset.id,
        "request_id": dataset.request_id,
        "owner_id": dataset.owner_id,
        "owner_username": owner.username if owner else None,
        "is_owner": is_dataset_owner(db, dataset, user),
        "title": dataset.title,
        "description": dataset.description,
        "record_count": dataset.record_count,
        "quality_score": dataset.quality_score,
        "status": dataset.status,
        "visibility": dataset.visibility,
        "has_data": bool(dataset.file_path and Path(dataset.file_path).exists()),
        "created_at": dataset.created_at,
        "updated_at": dataset.updated_at,
    }


@router.post("/")
def create_dataset(
    dataset: DatasetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if dataset.request_id is not None:
        request = db.query(DatasetRequest).filter(
            DatasetRequest.id == dataset.request_id
        ).first()

        if request is None:
            raise HTTPException(
                status_code=404,
                detail="Dataset request not found"
            )

        if request.user_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="You can only create datasets for your own requests"
            )

    new_dataset = Dataset(
        request_id=dataset.request_id,
        owner_id=current_user.id,
        title=dataset.title,
        description=dataset.description,
        visibility=dataset.visibility
    )

    db.add(new_dataset)
    db.commit()
    db.refresh(new_dataset)

    return {
        "message": "Dataset created successfully!",
        "dataset_id": new_dataset.id,
        "title": new_dataset.title,
        "description": new_dataset.description,
        "request_id": new_dataset.request_id,
        "status": new_dataset.status,
        "visibility": new_dataset.visibility
    }


@router.get("/")
def get_datasets(
    mine: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    datasets = db.query(Dataset).order_by(Dataset.id.desc()).all()

    visible = []

    for dataset in datasets:
        if mine:
            if is_dataset_owner(db, dataset, current_user):
                visible.append(dataset)
        elif can_view_dataset(db, dataset, current_user):
            visible.append(dataset)

    return [
        _serialize_dataset(db, dataset, current_user)
        for dataset in visible
    ]


@router.get("/{dataset_id}")
def get_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    dataset = get_viewable_dataset(db, dataset_id, current_user)
    data = _serialize_dataset(db, dataset, current_user)

    if data["is_owner"]:
        access_rows = db.query(DatasetAccess, User.username).join(
            User, User.id == DatasetAccess.user_id
        ).filter(DatasetAccess.dataset_id == dataset.id).all()

        data["access_list"] = [
            {
                "user_id": access.user_id,
                "username": username,
                "granted_at": access.granted_at,
            }
            for access, username in access_rows
        ]

    return data


@router.put("/{dataset_id}")
def update_dataset(
    dataset_id: int,
    dataset_data: DatasetUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    dataset = get_owned_dataset(db, dataset_id, current_user, "update")

    if dataset_data.title is not None:
        dataset.title = dataset_data.title

    if dataset_data.description is not None:
        dataset.description = dataset_data.description

    if dataset_data.visibility is not None:
        dataset.visibility = dataset_data.visibility

    dataset.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(dataset)

    return {
        "message": "Dataset updated successfully!",
        "dataset_id": dataset.id,
        "title": dataset.title,
        "description": dataset.description,
        "visibility": dataset.visibility
    }


@router.delete("/{dataset_id}")
def delete_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    dataset = get_owned_dataset(db, dataset_id, current_user, "delete")

    # Access grants reference the dataset, so remove them first.
    db.query(DatasetAccess).filter(
        DatasetAccess.dataset_id == dataset.id
    ).delete(synchronize_session=False)

    if dataset.file_path:
        Path(dataset.file_path).unlink(missing_ok=True)

    db.delete(dataset)
    db.commit()

    return {
        "message": "Dataset deleted successfully!"
    }


# ---------------------------------------------------------
# PREVIEW + DOWNLOAD
# ---------------------------------------------------------

@router.get("/{dataset_id}/preview")
def preview_dataset(
    dataset_id: int,
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    dataset = get_viewable_dataset(db, dataset_id, current_user)
    data = load_dataset(dataset.file_path)

    if data is None:
        raise HTTPException(
            status_code=404,
            detail="This dataset has no generated data yet"
        )

    columns, records = data

    return {
        "dataset_id": dataset.id,
        "columns": columns,
        "rows": records[:limit],
        "total_records": len(records),
        "showing": min(limit, len(records)),
    }


@router.get("/{dataset_id}/download")
def download_dataset(
    dataset_id: int,
    format: Literal["csv", "json", "xlsx"] = "csv",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    dataset = get_viewable_dataset(db, dataset_id, current_user)
    data = load_dataset(dataset.file_path)

    if data is None:
        raise HTTPException(
            status_code=404,
            detail="This dataset has no generated data yet"
        )

    columns, records = data

    safe_title = "".join(
        char if char.isalnum() or char in "-_" else "_"
        for char in dataset.title
    ).strip("_") or f"dataset_{dataset.id}"

    if format == "csv":
        # utf-8-sig so Excel opens non-English text correctly
        content = to_frame(columns, records).to_csv(index=False).encode(
            "utf-8-sig"
        )
        media_type = "text/csv"
    elif format == "json":
        content = json.dumps(
            records, ensure_ascii=False, indent=2, default=str
        ).encode("utf-8")
        media_type = "application/json"
    else:
        buffer = io.BytesIO()
        to_frame(columns, records).to_excel(
            buffer, index=False, engine="openpyxl"
        )
        content = buffer.getvalue()
        media_type = (
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )

    return StreamingResponse(
        io.BytesIO(content),
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="{safe_title}.{format}"'
            )
        },
    )


# ---------------------------------------------------------
# ACCESS CONTROL FOR RESTRICTED DATASETS
# ---------------------------------------------------------

@router.post("/{dataset_id}/access")
def grant_dataset_access(
    dataset_id: int,
    access_data: DatasetAccessCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    dataset = get_owned_dataset(db, dataset_id, current_user, "grant access to")

    # Access permissions only make sense for restricted datasets
    if dataset.visibility != "restricted":
        raise HTTPException(
            status_code=400,
            detail="Access can only be granted for restricted datasets"
        )

    if access_data.user_id is not None:
        user = db.query(User).filter(
            User.id == access_data.user_id
        ).first()
    else:
        user = db.query(User).filter(
            User.username == access_data.username.strip()
        ).first()

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    if user.id == current_user.id:
        raise HTTPException(
            status_code=400,
            detail="You already own this dataset"
        )

    existing_access = db.query(DatasetAccess).filter(
        DatasetAccess.dataset_id == dataset_id,
        DatasetAccess.user_id == user.id
    ).first()

    if existing_access:
        raise HTTPException(
            status_code=400,
            detail="User already has access to this dataset"
        )

    new_access = DatasetAccess(
        dataset_id=dataset_id,
        user_id=user.id
    )

    db.add(new_access)
    db.commit()
    db.refresh(new_access)

    return {
        "message": "Dataset access granted successfully!",
        "dataset_id": dataset_id,
        "user_id": user.id,
        "username": user.username
    }


@router.delete("/{dataset_id}/access/{user_id}")
def revoke_dataset_access(
    dataset_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    get_owned_dataset(db, dataset_id, current_user, "revoke access to")

    access = db.query(DatasetAccess).filter(
        DatasetAccess.dataset_id == dataset_id,
        DatasetAccess.user_id == user_id
    ).first()

    if access is None:
        raise HTTPException(
            status_code=404,
            detail="User does not have access to this dataset"
        )

    db.delete(access)
    db.commit()

    return {
        "message": "Dataset access revoked successfully!",
        "dataset_id": dataset_id,
        "user_id": user_id
    }
