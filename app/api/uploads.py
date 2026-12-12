from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.connection import get_db
from app.models.user import User
from app.services.contribution_service import (
    get_open_request,
    process_uploaded_file,
    store_contribution,
)
from app.services.file_upload import save_uploaded_file


router = APIRouter(
    prefix="/api/uploads",
    tags=["File Upload"]
)


@router.post("/")
async def upload_file(
    request_id: int,
    file: UploadFile = File(...),
    notes: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Upload a CSV / TSV / Excel / JSON file as a contribution.

    The file runs through the full pipeline (parse, standardize,
    compatibility check, schema validation, duplicate detection, quality
    scoring). Contributions with at least one valid row are stored as
    ``validated`` and wait for the requester's review; otherwise they are
    stored as ``invalid`` with the report explaining why.
    """
    get_open_request(db, request_id)

    result = await save_uploaded_file(
        file=file,
        user_id=current_user.id,
        request_id=request_id,
    )

    report, clean_records = process_uploaded_file(
        db, request_id, result["file_path"]
    )

    contribution = store_contribution(
        db,
        request_id=request_id,
        user_id=current_user.id,
        file_name=result["original_filename"],
        file_path=result["file_path"],
        source="upload",
        report=report,
        clean_records=clean_records,
        notes=notes,
    )

    return {
        "message": "File uploaded successfully",
        "contribution_id": contribution.id,
        "status": contribution.status,
        "file": {
            "original_filename": result["original_filename"],
            "stored_filename": result["stored_filename"],
            "file_size": result["file_size"],
        },
        "validation": report,
    }
