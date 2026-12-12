"""
Validate contributed records against a request's schema.

For each schema field this checks:
  * the column is present (required fields only),
  * required values are not empty,
  * the value matches the data type (and converts it to that type),
  * numeric values fall inside min/max (for text: the length range),
  * the value is one of the allowed values, when those are defined.

Valid rows come back converted to proper types and keyed by the schema's
field names, ready for standardization and integration.
"""

import json
import math
import re
from datetime import date, datetime
from urllib.parse import urlparse


MAX_REPORTED_ERRORS = 200

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

TRUE_VALUES = {"true", "yes", "y", "1", "t"}
FALSE_VALUES = {"false", "no", "n", "0", "f"}

DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%Y/%m/%d",
    "%d.%m.%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d %Y",
    "%B %d %Y",
)

DATETIME_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M",
    "%Y-%m-%d %H:%M",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y %H:%M:%S",
)

# Map the data types the schema builder can store to a canonical type.
TYPE_ALIASES = {
    "text": "text",
    "string": "text",
    "str": "text",
    "number": "number",
    "float": "number",
    "decimal": "number",
    "numeric": "number",
    "integer": "integer",
    "int": "integer",
    "boolean": "boolean",
    "bool": "boolean",
    "date": "date",
    "datetime": "datetime",
    "timestamp": "datetime",
    "url": "url",
    "email": "email",
}


def normalize_name(name) -> str:
    """Same rule as the standardization service: case/space/_/- insensitive."""
    normalized = (
        str(name)
        .strip()
        .lower()
        .replace("_", " ")
        .replace("-", " ")
    )

    return " ".join(normalized.split())


def canonical_type(data_type: str | None) -> str:
    return TYPE_ALIASES.get((data_type or "text").strip().lower(), "text")


def parse_allowed_values(raw) -> list[str] | None:
    if raw is None or raw == "":
        return None

    if isinstance(raw, list):
        values = raw
    else:
        try:
            values = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            values = [part for part in str(raw).split(",")]

    values = [str(value).strip() for value in values if str(value).strip()]

    return values or None


def is_missing(value) -> bool:
    if value is None:
        return True

    if isinstance(value, float) and math.isnan(value):
        return True

    if isinstance(value, str) and value.strip() == "":
        return True

    return False


class FieldError(ValueError):
    pass


def _to_number(value):
    if isinstance(value, bool):
        raise FieldError("expected a number")

    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = str(value).strip().replace(",", "")

        try:
            number = float(text)
        except ValueError:
            raise FieldError("expected a number")

    if math.isnan(number) or math.isinf(number):
        raise FieldError("expected a finite number")

    return int(number) if number.is_integer() else number


def _to_integer(value):
    number = _to_number(value)

    if isinstance(number, float):
        raise FieldError("expected a whole number")

    return number


def _to_boolean(value):
    if isinstance(value, bool):
        return value

    text = str(value).strip().lower()

    if text in TRUE_VALUES:
        return True

    if text in FALSE_VALUES:
        return False

    raise FieldError("expected true/false (or yes/no, 1/0)")


def _to_date(value):
    if isinstance(value, datetime):
        return value.date().isoformat()

    if isinstance(value, date):
        return value.isoformat()

    text = str(value).strip()

    for date_format in DATE_FORMATS:
        try:
            return datetime.strptime(text, date_format).date().isoformat()
        except ValueError:
            continue

    # Datetime strings are accepted for date fields; the time is dropped.
    for date_format in DATETIME_FORMATS:
        try:
            return datetime.strptime(text, date_format).date().isoformat()
        except ValueError:
            continue

    raise FieldError("expected a date such as 2026-01-31")


def _to_datetime(value):
    if isinstance(value, datetime):
        return value.isoformat()

    if isinstance(value, date):
        return datetime(value.year, value.month, value.day).isoformat()

    text = str(value).strip()

    for date_format in DATETIME_FORMATS + DATE_FORMATS:
        try:
            return datetime.strptime(text, date_format).isoformat()
        except ValueError:
            continue

    try:
        return datetime.fromisoformat(text).isoformat()
    except ValueError:
        raise FieldError("expected a date-time such as 2026-01-31 14:30")


def _to_url(value):
    text = str(value).strip()
    parsed = urlparse(text)

    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise FieldError("expected a URL starting with http:// or https://")

    return text


def _to_email(value):
    text = str(value).strip()

    if not EMAIL_PATTERN.match(text):
        raise FieldError("expected an email address")

    return text.lower()


def _to_text(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)

    return " ".join(str(value).split())


CONVERTERS = {
    "text": _to_text,
    "number": _to_number,
    "integer": _to_integer,
    "boolean": _to_boolean,
    "date": _to_date,
    "datetime": _to_datetime,
    "url": _to_url,
    "email": _to_email,
}


def _format_bound(value):
    if value is None:
        return None

    return int(value) if float(value).is_integer() else value


def validate_value(field: dict, raw_value):
    """Convert and check one value. Raises FieldError on failure."""
    field_type = canonical_type(field.get("data_type"))
    value = CONVERTERS[field_type](raw_value)

    min_value = field.get("min_value")
    max_value = field.get("max_value")

    if field_type in ("number", "integer"):
        if min_value is not None and value < min_value:
            raise FieldError(f"must be at least {_format_bound(min_value)}")

        if max_value is not None and value > max_value:
            raise FieldError(f"must be at most {_format_bound(max_value)}")

    elif field_type == "text":
        if min_value is not None and len(value) < min_value:
            raise FieldError(
                f"must be at least {_format_bound(min_value)} characters"
            )

        if max_value is not None and len(value) > max_value:
            raise FieldError(
                f"must be at most {_format_bound(max_value)} characters"
            )

    allowed_values = parse_allowed_values(field.get("allowed_values"))

    if allowed_values:
        lookup = {str(option).lower(): option for option in allowed_values}
        key = str(value).strip().lower()

        if key not in lookup:
            raise FieldError(
                f"must be one of {allowed_values}"
            )

        if field_type == "text":
            value = lookup[key]

    return value


def map_columns(columns: list[str], schema_fields: list[dict]) -> dict:
    """Map each schema field name to the matching input column (or None)."""
    by_normalized = {}

    for column in columns:
        by_normalized.setdefault(normalize_name(column), column)

    return {
        field["field_name"]: by_normalized.get(
            normalize_name(field["field_name"])
        )
        for field in schema_fields
    }


def _display_value(value):
    if value is None:
        return None

    if isinstance(value, (datetime, date)):
        return value.isoformat()

    text = str(value)

    return text if len(text) <= 80 else text[:77] + "..."


def validate_records(
    records: list[dict],
    columns: list[str],
    schema_fields: list[dict],
) -> dict:
    column_mapping = map_columns(columns, schema_fields)

    clean_records = []
    row_errors = []
    error_count = 0
    invalid_rows = 0
    rows_with_missing = 0

    for index, record in enumerate(records, start=1):
        clean = {}
        row_has_error = False
        row_has_missing = False

        for field in schema_fields:
            name = field["field_name"]
            column = column_mapping.get(name)
            raw_value = record.get(column) if column is not None else None

            if is_missing(raw_value):
                row_has_missing = True

                if field.get("is_required", True):
                    row_has_error = True
                    error_count += 1

                    if len(row_errors) < MAX_REPORTED_ERRORS:
                        row_errors.append({
                            "row": index,
                            "field": name,
                            "value": None,
                            "error": "required value is missing",
                        })

                clean[name] = None
                continue

            try:
                clean[name] = validate_value(field, raw_value)
            except FieldError as error:
                row_has_error = True
                error_count += 1

                if len(row_errors) < MAX_REPORTED_ERRORS:
                    row_errors.append({
                        "row": index,
                        "field": name,
                        "value": _display_value(raw_value),
                        "error": str(error),
                    })

        if row_has_missing:
            rows_with_missing += 1

        if row_has_error:
            invalid_rows += 1
        else:
            clean_records.append(clean)

    return {
        "column_mapping": column_mapping,
        "clean_records": clean_records,
        "total_records": len(records),
        "valid_records": len(clean_records),
        "invalid_records": invalid_rows,
        "records_with_missing_values": rows_with_missing,
        "error_count": error_count,
        "row_errors": row_errors,
        "row_errors_truncated": error_count > len(row_errors),
    }
