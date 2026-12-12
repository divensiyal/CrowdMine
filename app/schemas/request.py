from typing import Literal

from pydantic import BaseModel, Field


class DatasetRequestCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    target_records: int = Field(gt=0)


class DatasetRequestUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    target_records: int | None = Field(default=None, gt=0)


class DatasetBuildRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    description: str | None = None
    visibility: Literal["private", "restricted", "public"] | None = None
    # Records with the same values in these fields are treated as the same
    # record when merging contributions. Defaults to exact-match dedup.
    key_columns: list[str] | None = None
