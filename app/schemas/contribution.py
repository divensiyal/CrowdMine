from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


MAX_FORM_RECORDS = 500


class ContributionCreate(BaseModel):
    request_id: int
    file_name: str | None = None
    notes: str | None = None


class FormContributionCreate(BaseModel):
    """Records entered through the dynamic form generated from the schema."""
    request_id: int
    records: list[dict[str, Any]] = Field(min_length=1, max_length=MAX_FORM_RECORDS)
    notes: str | None = None


class ContributionReview(BaseModel):
    decision: Literal["accept", "reject"]
    notes: str | None = None


class ContributionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    request_id: int
    user_id: int
    file_name: str | None
    status: str
    notes: str | None
    source: str | None = None
    total_records: int | None = None
    valid_records: int | None = None
    quality_score: float | None = None
    review_notes: str | None = None
    created_at: datetime | None = None
    reviewed_at: datetime | None = None
