import pandas as pd

from app.services.schema_validation import (
    TYPE_ALIASES,
    is_empty,
    parse_value,
)


# A column is treated as numeric/boolean/date when at least this share
# of its non-empty values can be read as that type.
PARSE_THRESHOLD = 0.95

# String columns with few distinct values are categories ("Male",
# "Female"); long, wordy strings are free text.
MAX_CATEGORIES = 20
TEXT_MIN_AVERAGE_WORDS = 4

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff")

LATITUDE_NAMES = {"lat", "latitude"}
LONGITUDE_NAMES = {"lon", "lng", "long", "longitude"}


def _normalise_name(name) -> str:
    return " ".join(
        str(name).strip().lower().replace("_", " ").replace("-", " ").split()
    )


def _is_identifier_name(name: str) -> bool:
    words = name.split()
    return name == "id" or (len(words) > 1 and words[-1] == "id")


def _parse_rate(values: list, internal_type: str) -> float:
    if not values:
        return 0.0

    parsed = sum(
        1 for value in values
        if parse_value(value, internal_type)[1] is None
    )

    return parsed / len(values)


def _string_modality(values: list) -> str:
    text_values = [str(value).strip() for value in values]

    if all(value.lower().endswith(IMAGE_EXTENSIONS) for value in text_values):
        return "image_reference"

    average_words = sum(len(value.split()) for value in text_values) / len(text_values)

    if average_words >= TEXT_MIN_AVERAGE_WORDS:
        return "text"

    unique_count = len(set(value.lower() for value in text_values))

    if unique_count <= MAX_CATEGORIES or unique_count <= len(text_values) * 0.5:
        return "categorical"

    # Short strings that are nearly all different, such as names or codes.
    return "identifier"


def _infer_modality(values: list) -> str:
    if _parse_rate(values, "number") >= PARSE_THRESHOLD:
        return "numeric"

    if _parse_rate(values, "boolean") >= PARSE_THRESHOLD:
        return "boolean"

    if _parse_rate(values, "datetime") >= PARSE_THRESHOLD:
        return "datetime"

    return _string_modality(values)


def _modality_from_schema(internal_type: str, values: list) -> str:
    if internal_type in ("integer", "number"):
        return "numeric"

    if internal_type == "boolean":
        return "boolean"

    if internal_type in ("date", "datetime"):
        return "datetime"

    # Declared as string: the data decides between category, text, etc.
    return _string_modality(values)


def _numeric_summary(values: list) -> dict:
    numbers = pd.Series([
        parse_value(value, "number")[0]
        for value in values
        if parse_value(value, "number")[1] is None
    ], dtype=float)

    if numbers.empty:
        return {}

    return {
        "min": round(float(numbers.min()), 4),
        "max": round(float(numbers.max()), 4),
        "mean": round(float(numbers.mean()), 4),
        "std": round(float(numbers.std(ddof=0)), 4),
    }


def _hints(name: str, modality: str, summary: dict) -> list[str]:
    hints = []

    if modality == "numeric" and summary:
        if name in LATITUDE_NAMES and -90 <= summary["min"] and summary["max"] <= 90:
            hints.append("latitude")

        if name in LONGITUDE_NAMES and -180 <= summary["min"] and summary["max"] <= 180:
            hints.append("longitude")

    return hints


def profile_column(column_name, raw_values: list, schema_field: dict | None) -> dict:
    name = _normalise_name(column_name)
    values = [value for value in raw_values if not is_empty(value)]
    total = len(raw_values)

    declared_type = None
    source = "data"

    if schema_field is not None:
        declared_type = TYPE_ALIASES.get(
            str(schema_field["data_type"]).strip().lower()
        )

    if not values:
        modality = "empty"
    elif _is_identifier_name(name):
        modality = "identifier"
        source = "column name"
    elif declared_type is not None:
        modality = _modality_from_schema(declared_type, values)
        source = "schema"
    else:
        modality = _infer_modality(values)

    summary = _numeric_summary(values) if modality == "numeric" else {}

    return {
        "column": str(column_name),
        "modality": modality,
        "modality_source": source,
        "declared_type": schema_field["data_type"] if schema_field else None,
        "missing_rate": round(1 - len(values) / total, 4) if total else 0.0,
        "unique_count": len(set(str(value).strip().lower() for value in values)),
        "numeric_summary": summary,
        "hints": _hints(name, modality, summary),
    }


def profile_table(table: pd.DataFrame, schema_fields: list[dict]) -> dict:
    schema_by_name = {
        field["field_name"].strip().lower(): field
        for field in schema_fields
    }

    columns = [
        profile_column(
            column,
            table[column].tolist(),
            schema_by_name.get(str(column).strip().lower()),
        )
        for column in table.columns
    ]

    modality_counts = {}
    for column in columns:
        modality_counts[column["modality"]] = (
            modality_counts.get(column["modality"], 0) + 1
        )

    return {
        "row_count": len(table),
        "column_count": len(table.columns),
        "modality_counts": modality_counts,
        "columns": columns,
    }
