from fastapi import APIRouter, Depends, HTTPException

from app.core.dependencies import get_current_user
from app.models.user import User
from app.services.data_validation import validate_file
from app.services.file_upload import resolve_upload_path


router = APIRouter(
    prefix="/api/validation",
    tags=["Data Validation"]
)


@router.post("/")
def validate_uploaded_file(
    file_path: str,
    current_user: User = Depends(get_current_user),
):
    # Only files inside the uploads folder may be checked, so this endpoint
    # cannot be used to probe arbitrary paths on the server.
    resolved = resolve_upload_path(file_path)

    if resolved is None:
        raise HTTPException(
            status_code=400,
            detail="file_path must point to a file inside the uploads folder"
        )

    return validate_file(str(resolved))
