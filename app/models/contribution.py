from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.sql import func

from app.database.base import Base


# Contribution lifecycle:
#   validated -> passed schema validation, waiting for the requester's review
#   invalid   -> failed validation (wrong file, missing required columns,
#                or no valid rows at all)
#   accepted  -> approved by the requester, included in the dataset build
#   rejected  -> declined by the requester
CONTRIBUTION_STATUSES = ("validated", "invalid", "accepted", "rejected")


class Contribution(Base):
    __tablename__ = "contributions"

    id = Column(Integer, primary_key=True, index=True)

    request_id = Column(
        Integer,
        ForeignKey("dataset_requests.id"),
        nullable=False
    )

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    file_name = Column(String(255), nullable=True)

    status = Column(
        String(50),
        nullable=False,
        default="uploaded"
    )

    notes = Column(Text, nullable=True)

    # "upload" (CSV / Excel / JSON file) or "form" (dynamic form entry)
    source = Column(String(20), nullable=True, default="upload")

    # Original file as uploaded / submitted
    file_path = Column(Text, nullable=True)

    # Validated + standardized records (JSON list) produced by the pipeline
    processed_file_path = Column(Text, nullable=True)

    total_records = Column(Integer, nullable=True, default=0)
    valid_records = Column(Integer, nullable=True, default=0)
    quality_score = Column(Float, nullable=True)

    # Full pipeline report (JSON string)
    validation_report = Column(Text, nullable=True)

    review_notes = Column(Text, nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
