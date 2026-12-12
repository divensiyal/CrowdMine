from fastapi import APIRouter, Depends

from app.core.dependencies import get_current_user
from app.models.user import User
from app.services.data_quality import calculate_quality


router = APIRouter(
    prefix="/api/quality",
    tags=["Data Quality"]
)


@router.post("/")
def quality_check(
    total_records: int,
    valid_records: int,
    missing_values: int = 0,
    duplicate_records: int = 0,
    current_user: User = Depends(get_current_user),
):
    return calculate_quality(
        total_records,
        valid_records,
        missing_values,
        duplicate_records,
    )
