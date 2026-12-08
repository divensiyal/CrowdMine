from pydantic import BaseModel, field_validator

from app.core.categories import CATEGORIES


def _known_category(value: str | None) -> str | None:
    if value is not None and value not in CATEGORIES:
        raise ValueError(f"category must be one of: {', '.join(CATEGORIES)}")
    return value


class DatasetRequestCreate(BaseModel):
    title: str
    description: str | None = None
    target_records: int
    category: str | None = None

    _check_category = field_validator("category")(_known_category)


class DatasetRequestUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    target_records: int | None = None
    category: str | None = None

    _check_category = field_validator("category")(_known_category)
