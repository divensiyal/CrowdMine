"""
CrowdMine contribution processing pipeline.

    parse -> standardize -> compatibility check -> schema validation
          -> duplicate detection -> quality scoring

Every stage reuses the existing services in ``app/services``. The pipeline
returns a JSON-serialisable report plus the clean, typed records that pass
validation. Clean records are later merged into the request's dataset by
the integration service (see ``app/processing/dataset_builder.py``).
"""

import json
from pathlib import Path

from app.services.compatibility import check_compatibility
from app.services.data_quality import calculate_quality
from app.services.duplicate_detection import detect_duplicates
from app.services.file_parser import FileParseError, parse_file
from app.services.schema_validation import normalize_name, validate_records
from app.services.standardization import standardize_records


def schema_fields_to_dicts(fields) -> list[dict]:
    return [
        {
            "field_name": field.field_name,
            "data_type": field.data_type,
            "is_required": field.is_required,
            "description": field.description,
            "min_value": field.min_value,
            "max_value": field.max_value,
            "allowed_values": field.allowed_values,
        }
        for field in fields
    ]


def _failed_report(message: str, stage: str = "parse") -> dict:
    stages = [
        {"name": "parse", "status": "failed" if stage == "parse" else "passed"},
    ]

    if stage == "compatibility":
        stages.append({"name": "standardize", "status": "passed"})
        stages.append({"name": "compatibility", "status": "failed"})

    return {
        "valid": False,
        "errors": [message],
        "stages": stages,
        "summary": {
            "total_records": 0,
            "valid_records": 0,
            "invalid_records": 0,
            "duplicate_records": 0,
            "records_with_missing_values": 0,
        },
        "compatibility": None,
        "quality": None,
        "row_errors": [],
        "row_errors_truncated": False,
    }


def process_records(
    columns: list[str],
    records: list[dict],
    schema_fields: list[dict],
) -> tuple[dict, list[dict]]:
    """Run the pipeline on already-parsed records."""
    if not schema_fields:
        return _failed_report(
            "This request has no schema fields to validate against.",
            stage="parse",
        ), []

    if not records:
        return _failed_report("No records were submitted."), []

    # 1. Standardization of raw input (existing service): normalised headers,
    #    trimmed values, empty strings -> None.
    standardized = standardize_records(records)["records"]
    normalized_columns = [normalize_name(column) for column in columns]

    # 2. Compatibility check (existing service) against required fields.
    original_names = {
        normalize_name(field["field_name"]): field["field_name"]
        for field in schema_fields
    }
    required = [
        normalize_name(field["field_name"])
        for field in schema_fields
        if field.get("is_required", True)
    ]
    optional = [
        normalize_name(field["field_name"])
        for field in schema_fields
        if not field.get("is_required", True)
    ]

    compatibility = check_compatibility(required, normalized_columns)

    missing_required = [
        original_names[name] for name in compatibility["missing_columns"]
    ]
    missing_optional = [
        original_names[name]
        for name in optional
        if name not in set(normalized_columns)
    ]
    extra_columns = [
        column for column in columns
        if normalize_name(column) not in original_names
    ]

    compatibility_report = {
        "compatible": compatibility["compatible"],
        "score": compatibility["score"],
        "missing_required_columns": missing_required,
        "missing_optional_columns": missing_optional,
        "extra_columns": extra_columns,
    }

    if not compatibility["compatible"]:
        report = _failed_report(
            "Missing required columns: " + ", ".join(missing_required),
            stage="compatibility",
        )
        report["compatibility"] = compatibility_report
        report["summary"]["total_records"] = len(records)
        report["summary"]["invalid_records"] = len(records)
        return report, []

    # 3. Row-level schema validation (types, required, ranges, allowed values)
    validation = validate_records(
        standardized,
        normalized_columns,
        schema_fields,
    )

    # Show the contributor's own column names in the mapping.
    column_lookup = dict(zip(normalized_columns, columns))
    compatibility_report["column_mapping"] = {
        field: column_lookup.get(column) if column else None
        for field, column in validation["column_mapping"].items()
    }

    clean_records = validation["clean_records"]

    # 4. Duplicate detection (existing service) on the clean records.
    duplicates = detect_duplicates(clean_records)

    # 5. Quality scoring (existing service).
    quality = calculate_quality(
        total_records=validation["total_records"],
        valid_records=validation["valid_records"],
        missing_values=validation["records_with_missing_values"],
        duplicate_records=duplicates["duplicate_records"],
    )

    has_valid_rows = validation["valid_records"] > 0

    errors = []

    if not has_valid_rows:
        errors.append("No rows passed validation.")

    report = {
        "valid": has_valid_rows,
        "errors": errors,
        "stages": [
            {"name": "parse", "status": "passed"},
            {"name": "standardize", "status": "passed"},
            {"name": "compatibility", "status": "passed"},
            {
                "name": "validation",
                "status": (
                    "passed" if validation["invalid_records"] == 0
                    else "warning" if has_valid_rows
                    else "failed"
                ),
            },
            {
                "name": "duplicates",
                "status": (
                    "passed" if duplicates["duplicate_records"] == 0
                    else "warning"
                ),
            },
            {"name": "quality", "status": "passed"},
        ],
        "summary": {
            "total_records": validation["total_records"],
            "valid_records": validation["valid_records"],
            "invalid_records": validation["invalid_records"],
            "duplicate_records": duplicates["duplicate_records"],
            "records_with_missing_values": (
                validation["records_with_missing_values"]
            ),
        },
        "compatibility": compatibility_report,
        "quality": quality,
        "row_errors": validation["row_errors"],
        "row_errors_truncated": validation["row_errors_truncated"],
    }

    return report, clean_records


def process_file(file_path: str, schema_fields: list[dict]):
    try:
        columns, records = parse_file(file_path)
    except FileParseError as error:
        return _failed_report(str(error)), []

    return process_records(columns, records, schema_fields)


def save_clean_records(records: list[dict], source_path: str) -> str:
    path = Path(source_path)
    output = path.with_name(f"{path.stem}.clean.json")

    with output.open("w", encoding="utf-8") as file:
        json.dump(records, file, ensure_ascii=False, default=str)

    return str(output)


def load_clean_records(path: str | None) -> list[dict]:
    if not path or not Path(path).exists():
        return []

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)
