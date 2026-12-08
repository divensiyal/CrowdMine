from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.connection import get_db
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
    db: Session = Depends(get_db),
):
    # Only stored uploads the user may access can be validated.
    path = resolve_upload_path(file_path, current_user, db)

    return validate_file(str(path))
