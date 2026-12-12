from fastapi import APIRouter, Depends

from app.core.dependencies import get_current_user
from app.models.user import User
from app.services.compatibility import check_compatibility


router = APIRouter(
    prefix="/api/compatibility",
    tags=["Compatibility Engine"]
)


@router.post("/")
def compatibility_check(
    expected_columns: list[str],
    actual_columns: list[str],
    current_user: User = Depends(get_current_user),
):
    return check_compatibility(
        expected_columns,
        actual_columns
    )
