import difflib
import json
import math
from datetime import date, datetime
from pathlib import Path

import pandas as pd
from sqlalchemy.orm import Session

from app.models.schema_field import SchemaField


# data_type is free text in the schema builder, so several common
# spellings are mapped to one internal type name.
TYPE_ALIASES = {
    "int": "integer",
    "integer": "integer",
    "float": "number",
    "double": "number",
    "decimal": "number",
    "number": "number",
    "numeric": "number",
    "bool": "boolean",
    "boolean": "boolean",
    "date": "date",
    "datetime": "datetime",
    "timestamp": "datetime",
    "str": "string",
    "string": "string",
    "text": "string",
    "category": "string",
    "categorical": "string",
    "url": "string",
    # Image fields hold the image's file name inside an uploaded ZIP.
    "image": "string",
    "file": "string",
}

TRUE_VALUES = {"true", "yes", "y", "1"}
FALSE_VALUES = {"false", "no", "n", "0"}

# Stops a very bad file from producing an enormous response.
MAX_REPORTED_ISSUES = 1000

FIELD_DEFAULTS = {
    "is_required": True,
    "min_value": None,
    "max_value": None,
    "allowed_values": None,
}


def load_schema_fields(db: Session, request_id: int) -> list[dict]:
    fields = db.query(SchemaField).filter(
        SchemaField.request_id == request_id
    ).all()

    return [
        {
            "field_name": field.field_name,
            "data_type": field.data_type,
            "is_required": field.is_required,
            "description": field.description,
            "min_value": field.min_value,
            "max_value": field.max_value,
            "allowed_values": (
                json.loads(field.allowed_values)
                if field.allowed_values
                else None
            ),
        }
        for field in fields
    ]


def load_table(file_path: str) -> pd.DataFrame:
    path = Path(file_path)
    extension = path.suffix.lower()

    if extension == ".csv":
        # dtype=str and keep_default_na=False keep every value exactly as
        # written, so "007" stays "007" and blanks stay "".
        return pd.read_csv(
            path,
            dtype=str,
            keep_default_na=False,
            encoding="utf-8",
        )

    if extension == ".json":
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)

        if isinstance(data, dict):
            data = [data]

        if not isinstance(data, list) or not all(
            isinstance(item, dict) for item in data
        ):
            raise ValueError(
                "JSON must be an object or a list of objects"
            )

        return pd.DataFrame(data, dtype=object)

    raise ValueError(
        f"Schema validation is not supported for {extension} files"
    )


def is_empty(value) -> bool:
    if value is None:
        return True

    if isinstance(value, float) and math.isnan(value):
        return True

    return isinstance(value, str) and value.strip() == ""


def parse_value(value, internal_type: str):
    # Returns (parsed_value, error_message). error_message is None
    # when the value matches the declared type.
    text = str(value).strip()

    if internal_type == "integer":
        if isinstance(value, bool):
            return None, "expected an integer, got a boolean"

        try:
            return int(text), None
        except ValueError:
            pass

        try:
            number = float(text)
        except ValueError:
            return None, f"'{value}' is not an integer"

        if number.is_integer():
            return int(number), None

        return None, f"'{value}' is not a whole number"

    if internal_type == "number":
        if isinstance(value, bool):
            return None, "expected a number, got a boolean"

        try:
            number = float(text)
        except ValueError:
            return None, f"'{value}' is not a number"

        if math.isnan(number) or math.isinf(number):
            return None, f"'{value}' is not a finite number"

        return number, None

    if internal_type == "boolean":
        if isinstance(value, bool):
            return value, None

        if text.lower() in TRUE_VALUES:
            return True, None

        if text.lower() in FALSE_VALUES:
            return False, None

        return None, f"'{value}' is not a boolean (use true/false or yes/no)"

    if internal_type == "date":
        try:
            return date.fromisoformat(text), None
        except ValueError:
            return None, f"'{value}' is not a date in YYYY-MM-DD format"

    if internal_type == "datetime":
        try:
            return datetime.fromisoformat(text), None
        except ValueError:
            return None, f"'{value}' is not an ISO date-time"

    return text, None


def _issue(row, field, check, message, status="fail", suggestion=None) -> dict:
    return {
        "row": row,
        "field": field,
        "check": check,
        "status": status,
        "message": message,
        "suggestion": suggestion,
    }


def closest_allowed(value, allowed_values: list) -> str | None:
    # The allowed value spelled most like the given one, if any is close
    # enough to be a likely intended value ("Femal" -> "Female").
    options = {str(option).strip().lower(): str(option) for option in allowed_values}
    match = difflib.get_close_matches(str(value).strip().lower(), list(options), n=1, cutoff=0.6)
    return options[match[0]] if match else None


def validate_against_schema(
    table: pd.DataFrame,
    schema_fields: list[dict],
) -> dict:
    # Optional settings left out of a field count as "not set", matching
    # how fields loaded from the database look.
    schema_fields = [{**FIELD_DEFAULTS, **field} for field in schema_fields]

    file_issues = []
    row_issues = []

    if not schema_fields:
        return {
            "status": "skipped",
            "reason": "This request has no schema fields defined",
            "total_rows": len(table),
            "valid_rows": None,
            "invalid_rows": None,
            "missing_values": None,
            "file_issues": [],
            "row_issues": [],
        }

    # Match file columns to schema fields ignoring case and spaces,
    # the same rule used by the compatibility module.
    file_columns = {
        str(column).strip().lower(): column
        for column in table.columns
    }

    schema_names = {
        field["field_name"].strip().lower()
        for field in schema_fields
    }

    checked_fields = []

    for field in schema_fields:
        name = field["field_name"]
        column = file_columns.get(name.strip().lower())

        if column is None:
            file_issues.append(_issue(
                None,
                name,
                "column_present",
                f"Column '{name}' is missing from the file",
                status="fail" if field["is_required"] else "warning",
            ))
            continue

        internal_type = TYPE_ALIASES.get(
            str(field["data_type"]).strip().lower()
        )

        if internal_type is None:
            file_issues.append(_issue(
                None,
                name,
                "type",
                f"Data type '{field['data_type']}' is not recognised, "
                "so its values were not type-checked",
                status="warning",
            ))
            internal_type = "string"

        allowed = None
        if field["allowed_values"]:
            allowed = {
                str(value).strip().lower()
                for value in field["allowed_values"]
            }

        checked_fields.append((field, column, internal_type, allowed))

    for extra in sorted(set(file_columns) - schema_names):
        file_issues.append(_issue(
            None,
            file_columns[extra],
            "column_expected",
            f"Column '{file_columns[extra]}' is not part of the schema",
            status="warning",
        ))

    missing_required_column = any(
        issue["check"] == "column_present" and issue["status"] == "fail"
        for issue in file_issues
    )

    invalid_row_numbers = set()
    missing_values = 0

    # Row 1 is the first data row (the line after the CSV header).
    for row_number, record in enumerate(
        table.to_dict(orient="records"),
        start=1,
    ):
        for field, column, internal_type, allowed in checked_fields:
            name = field["field_name"]
            value = record.get(column)

            if is_empty(value):
                missing_values += 1

                if field["is_required"]:
                    row_issues.append(_issue(
                        row_number,
                        name,
                        "required",
                        f"Required field '{name}' is empty",
                    ))
                    invalid_row_numbers.add(row_number)

                continue

            parsed, error = parse_value(value, internal_type)

            if error:
                row_issues.append(_issue(
                    row_number, name, "type", error
                ))
                invalid_row_numbers.add(row_number)
                continue

            if internal_type in ("integer", "number"):
                if (
                    field["min_value"] is not None
                    and parsed < field["min_value"]
                ):
                    row_issues.append(_issue(
                        row_number,
                        name,
                        "min_value",
                        f"{parsed} is below the minimum "
                        f"{field['min_value']}",
                    ))
                    invalid_row_numbers.add(row_number)

                if (
                    field["max_value"] is not None
                    and parsed > field["max_value"]
                ):
                    row_issues.append(_issue(
                        row_number,
                        name,
                        "max_value",
                        f"{parsed} is above the maximum "
                        f"{field['max_value']}",
                    ))
                    invalid_row_numbers.add(row_number)

            if (
                allowed is not None
                and str(value).strip().lower() not in allowed
            ):
                row_issues.append(_issue(
                    row_number,
                    name,
                    "allowed_values",
                    f"'{value}' is not one of {field['allowed_values']}",
                    suggestion=closest_allowed(value, field["allowed_values"]),
                ))
                invalid_row_numbers.add(row_number)

    total_rows = len(table)

    # A missing required column makes every row invalid.
    if missing_required_column:
        valid_rows = 0
    else:
        valid_rows = total_rows - len(invalid_row_numbers)

    return {
        "status": "completed",
        "total_rows": total_rows,
        "valid_rows": valid_rows,
        "invalid_rows": total_rows - valid_rows,
        "missing_values": missing_values,
        "file_issues": file_issues,
        "row_issues": row_issues[:MAX_REPORTED_ISSUES],
        "row_issues_total": len(row_issues),
    }


def validate_file_against_schema(
    file_path: str,
    schema_fields: list[dict],
) -> dict:
    try:
        table = load_table(file_path)
    except (
        OSError,
        ValueError,
        UnicodeDecodeError,
        pd.errors.ParserError,
        pd.errors.EmptyDataError,
    ) as error:
        return {
            "status": "error",
            "reason": f"Could not read file as a table: {error}",
        }

    return validate_against_schema(table, schema_fields)
