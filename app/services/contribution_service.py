"""Create contributions by running submitted data through the pipeline."""

import json

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.contribution import Contribution
from app.models.dataset_request import DatasetRequest
from app.models.schema_field import SchemaField
from app.processing.pipeline import (
    process_file,
    process_records,
    save_clean_records,
    schema_fields_to_dicts,
)


def get_open_request(db: Session, request_id: int) -> DatasetRequest:
    request = db.query(DatasetRequest).filter(
        DatasetRequest.id == request_id
    ).first()

    if request is None:
        raise HTTPException(
            status_code=404,
            detail="Dataset request not found"
        )

    if request.status != "published":
        raise HTTPException(
            status_code=400,
            detail="This request is not accepting contributions"
        )

    return request


def get_schema(db: Session, request_id: int) -> list[dict]:
    fields = db.query(SchemaField).filter(
        SchemaField.request_id == request_id
    ).order_by(SchemaField.id).all()

    return schema_fields_to_dicts(fields)


def store_contribution(
    db: Session,
    *,
    request_id: int,
    user_id: int,
    file_name: str,
    file_path: str,
    source: str,
    report: dict,
    clean_records: list[dict],
    notes: str | None = None,
) -> Contribution:
    processed_path = (
        save_clean_records(clean_records, file_path)
        if clean_records
        else None
    )

    summary = report.get("summary") or {}
    quality = report.get("quality") or {}

    contribution = Contribution(
        request_id=request_id,
        user_id=user_id,
        file_name=file_name,
        file_path=file_path,
        processed_file_path=processed_path,
        source=source,
        status="validated" if report.get("valid") else "invalid",
        notes=notes,
        total_records=summary.get("total_records", 0),
        valid_records=summary.get("valid_records", 0),
        quality_score=quality.get("quality_score"),
        validation_report=json.dumps(report, default=str),
    )

    db.add(contribution)
    db.commit()
    db.refresh(contribution)

    return contribution


def process_uploaded_file(db: Session, request_id: int, file_path: str):
    return process_file(file_path, get_schema(db, request_id))


def process_form_records(db: Session, request_id: int, records: list[dict]):
    columns: list[str] = []

    for record in records:
        for key in record.keys():
            if key not in columns:
                columns.append(key)

    return process_records(columns, records, get_schema(db, request_id))
