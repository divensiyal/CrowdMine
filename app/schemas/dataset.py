from typing import Literal

from pydantic import BaseModel, Field, model_validator


class DatasetCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    request_id: int | None = None
    visibility: Literal["private", "restricted", "public"] = "private"


class DatasetUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    visibility: Literal["private", "restricted", "public"] | None = None


class DatasetAccessCreate(BaseModel):
    """Grant access by user id or by username."""
    user_id: int | None = None
    username: str | None = None

    @model_validator(mode="after")
    def require_user(self):
        if self.user_id is None and not (self.username or "").strip():
            raise ValueError("Provide a user_id or a username")

        return self
