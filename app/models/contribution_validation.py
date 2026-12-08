from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.sql import func

from app.database.base import Base


class ContributionValidation(Base):
    # The AI validation report saved for an uploaded contribution. Kept in
    # its own table so the existing contributions table is not altered.
    __tablename__ = "contribution_validations"

    id = Column(Integer, primary_key=True, index=True)

    contribution_id = Column(
        Integer,
        ForeignKey("contributions.id"),
        nullable=False,
        unique=True,
        index=True
    )

    request_id = Column(
        Integer,
        ForeignKey("dataset_requests.id"),
        nullable=False,
        index=True
    )

    # Where the uploaded file is stored, so later checks can learn from it.
    file_path = Column(String(500), nullable=False)

    # validated, needs_review or invalid
    status = Column(String(30), nullable=False)

    # JSON text: the report's summary, and the full report.
    summary = Column(Text, nullable=False)
    report = Column(Text, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
