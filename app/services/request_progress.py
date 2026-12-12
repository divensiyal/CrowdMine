from sqlalchemy.orm import Session

from app.models.contribution import Contribution
from app.models.dataset_request import DatasetRequest


def calculate_progress(db: Session, request: DatasetRequest) -> dict:
    """How far a request is towards its target number of records."""
    contributions = db.query(Contribution).filter(
        Contribution.request_id == request.id
    ).all()

    accepted = [c for c in contributions if c.status == "accepted"]
    pending = [c for c in contributions if c.status == "validated"]

    accepted_records = sum(c.valid_records or 0 for c in accepted)
    pending_records = sum(c.valid_records or 0 for c in pending)

    target = request.target_records or 0

    percent = (
        min(round(accepted_records / target * 100, 1), 100.0)
        if target > 0
        else 0.0
    )

    return {
        "total_contributions": len(contributions),
        "pending_review": len(pending),
        "accepted_contributions": len(accepted),
        "accepted_records": accepted_records,
        "pending_records": pending_records,
        "target_records": target,
        "percent_complete": percent,
        "contributors": len({c.user_id for c in contributions}),
    }
