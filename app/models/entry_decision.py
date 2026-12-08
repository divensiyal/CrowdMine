from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from app.database.base import Base


class EntryDecision(Base):
    # The request owner's decision on a flagged entry: "removed" leaves it
    # out of the clean data (and out of what the AI learns from), "kept"
    # means it was reviewed and accepted. Uploaded files are never changed,
    # so every decision can be undone.
    __tablename__ = "entry_decisions"
    __table_args__ = (UniqueConstraint("contribution_id", "row", name="uq_entry_decision"),)

    id = Column(Integer, primary_key=True, index=True)

    contribution_id = Column(
        Integer,
        ForeignKey("contributions.id"),
        nullable=False,
        index=True
    )

    request_id = Column(
        Integer,
        ForeignKey("dataset_requests.id"),
        nullable=False,
        index=True
    )

    # The row in the contribution's file (1 = first data row), or 0 for the
    # whole file when the problem is with the file itself.
    row = Column(Integer, nullable=False)

    decision = Column(String(20), nullable=False)

    decided_by = Column(Integer, ForeignKey("users.id"), nullable=False)

    decided_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
