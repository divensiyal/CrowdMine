"""
Read contribution files (CSV / TSV / Excel / JSON) into a list of records.

Every parser returns ``(columns, records)`` where ``records`` is a list of
plain dicts. Empty cells become ``None`` so later stages can treat
"missing" consistently across formats.
"""

import json
import math
from pathlib import Path

import pandas as pd


SUPPORTED_EXTENSIONS = {".csv", ".tsv", ".xlsx", ".json"}


class FileParseError(ValueError):
    """Raised when a contribution file cannot be read as a table."""


def _clean_value(value):
    if value is None:
        return None

    if isinstance(value, float) and math.isnan(value):
        return None

    if value is pd.NaT:
        return None

    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()

    if isinstance(value, str) and value.strip() == "":
        return None

    # numpy scalars -> python scalars
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        try:
            return value.item()
        except (ValueError, AttributeError):
            return value

    return value


def _frame_to_records(frame: pd.DataFrame):
    frame = frame.dropna(how="all")

    columns = [str(column).strip() for column in frame.columns]

    if not columns:
        raise FileParseError("The file has no columns.")

    unnamed = [
        column for column in columns
        if column == "" or column.lower().startswith("unnamed:")
    ]

    if len(unnamed) == len(columns):
        raise FileParseError("The file has no header row.")

    seen = set()
    duplicates = set()

    for column in columns:
        key = column.lower()

        if key in seen:
            duplicates.add(column)

        seen.add(key)

    if duplicates:
        raise FileParseError(
            f"Duplicate column names: {sorted(duplicates)}"
        )

    frame.columns = columns

    records = [
        {column: _clean_value(value) for column, value in row.items()}
        for row in frame.to_dict(orient="records")
    ]

    return columns, records


def _read_delimited(path: Path, separator: str):
    try:
        frame = pd.read_csv(
            path,
            sep=separator,
            dtype=str,
            keep_default_na=False,
            skipinitialspace=True,
            encoding="utf-8-sig",
        )
    except pd.errors.EmptyDataError:
        raise FileParseError("The file is empty.")
    except pd.errors.ParserError as error:
        raise FileParseError(f"Could not parse the file: {error}")
    except UnicodeDecodeError:
        raise FileParseError("The file must be UTF-8 encoded.")

    return frame


def _read_excel(path: Path):
    try:
        # First sheet only; values keep their Excel types (numbers, dates).
        frame = pd.read_excel(path, sheet_name=0, engine="openpyxl")
    except ValueError as error:
        raise FileParseError(f"Could not read the Excel file: {error}")
    except Exception as error:  # openpyxl raises a variety of errors
        raise FileParseError(f"Could not read the Excel file: {error}")

    return frame


def _read_json(path: Path):
    try:
        with path.open("r", encoding="utf-8-sig") as file:
            data = json.load(file)
    except json.JSONDecodeError as error:
        raise FileParseError(f"Invalid JSON: {error}")
    except UnicodeDecodeError:
        raise FileParseError("The file must be UTF-8 encoded.")

    # Accept either a list of objects or {"records": [...]}
    if isinstance(data, dict) and isinstance(data.get("records"), list):
        data = data["records"]

    if not isinstance(data, list) or not all(
        isinstance(item, dict) for item in data
    ):
        raise FileParseError(
            "JSON contributions must be a list of objects, "
            "e.g. [{\"field\": \"value\"}]."
        )

    if not data:
        raise FileParseError("The file contains no records.")

    columns = []

    for item in data:
        for key in item.keys():
            if str(key) not in columns:
                columns.append(str(key))

    records = [
        {column: _clean_value(item.get(column)) for column in columns}
        for item in data
    ]

    return columns, records


def parse_file(file_path: str):
    path = Path(file_path)

    if not path.exists():
        raise FileParseError("File does not exist.")

    extension = path.suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise FileParseError(
            f"Unsupported file type: {extension}. "
            f"Use one of {sorted(SUPPORTED_EXTENSIONS)}."
        )

    if path.stat().st_size == 0:
        raise FileParseError("The file is empty.")

    if extension == ".json":
        return _read_json(path)

    if extension == ".xlsx":
        frame = _read_excel(path)
    elif extension == ".tsv":
        frame = _read_delimited(path, "\t")
    else:
        frame = _read_delimited(path, ",")

    columns, records = _frame_to_records(frame)

    if not records:
        raise FileParseError("The file has a header but no data rows.")

    return columns, records
