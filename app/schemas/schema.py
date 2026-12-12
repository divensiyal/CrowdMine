from pydantic import BaseModel, Field, field_validator

from app.services.schema_validation import TYPE_ALIASES


SUPPORTED_DATA_TYPES = sorted(TYPE_ALIASES.keys())


def _check_data_type(value: str | None) -> str | None:
    if value is None:
        return value

    normalized = value.strip().lower()

    if normalized not in TYPE_ALIASES:
        raise ValueError(
            f"Unsupported data type '{value}'. "
            f"Use one of: {', '.join(SUPPORTED_DATA_TYPES)}"
        )

    return normalized


class SchemaFieldCreate(BaseModel):
    field_name: str = Field(min_length=1, max_length=100)
    data_type: str
    is_required: bool = True
    description: str | None = None
    min_value: float | None = None
    max_value: float | None = None
    allowed_values: list[str] | None = None

    @field_validator("field_name")
    @classmethod
    def strip_field_name(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Field name cannot be empty")

        return value

    @field_validator("data_type")
    @classmethod
    def validate_data_type(cls, value: str) -> str:
        return _check_data_type(value)


class SchemaFieldUpdate(BaseModel):
    field_name: str | None = Field(default=None, min_length=1, max_length=100)
    data_type: str | None = None
    is_required: bool | None = None
    description: str | None = None
    min_value: float | None = None
    max_value: float | None = None
    allowed_values: list[str] | None = None

    @field_validator("data_type")
    @classmethod
    def validate_data_type(cls, value: str | None) -> str | None:
        return _check_data_type(value)
