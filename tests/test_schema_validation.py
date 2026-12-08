import tempfile
from pathlib import Path

import pandas as pd

from app.services.schema_validation import (
    validate_against_schema,
    validate_file_against_schema,
)


SCHEMA = [
    {
        "field_name": "age",
        "data_type": "integer",
        "is_required": True,
        "min_value": 0,
        "max_value": 120,
        "allowed_values": None,
    },
    {
        "field_name": "gender",
        "data_type": "string",
        "is_required": False,
        "min_value": None,
        "max_value": None,
        "allowed_values": ["Male", "Female"],
    },
]


def _table(rows):
    return pd.DataFrame(rows, dtype=str)


def test_all_rows_valid():
    result = validate_against_schema(
        _table([
            {"age": "25", "gender": "Male"},
            {"age": "40", "gender": "female"},
        ]),
        SCHEMA,
    )

    assert result["status"] == "completed"
    assert result["valid_rows"] == 2
    assert result["row_issues"] == []


def test_each_rule_is_detected():
    result = validate_against_schema(
        _table([
            {"age": "25", "gender": "Male"},
            {"age": "", "gender": "Male"},
            {"age": "abc", "gender": "Male"},
            {"age": "250", "gender": "Male"},
            {"age": "30", "gender": "X"},
        ]),
        SCHEMA,
    )

    checks = {
        issue["row"]: issue["check"]
        for issue in result["row_issues"]
    }

    assert checks == {
        2: "required",
        3: "type",
        4: "max_value",
        5: "allowed_values",
    }
    assert result["valid_rows"] == 1
    assert result["missing_values"] == 1


def test_optional_blank_is_not_an_error():
    result = validate_against_schema(
        _table([{"age": "30", "gender": ""}]),
        SCHEMA,
    )

    assert result["valid_rows"] == 1
    assert result["missing_values"] == 1


def test_missing_required_column_fails_whole_file():
    result = validate_against_schema(
        _table([{"gender": "Male"}]),
        SCHEMA,
    )

    assert result["valid_rows"] == 0
    assert result["file_issues"][0]["check"] == "column_present"
    assert result["file_issues"][0]["status"] == "fail"


def test_unknown_type_gives_warning():
    schema = [{
        "field_name": "location",
        "data_type": "geopoint",
        "is_required": True,
        "min_value": None,
        "max_value": None,
        "allowed_values": None,
    }]

    result = validate_against_schema(
        _table([{"location": "12.9,77.5"}]),
        schema,
    )

    assert result["valid_rows"] == 1
    assert result["file_issues"][0]["status"] == "warning"


def test_no_schema_is_skipped():
    result = validate_against_schema(_table([{"a": "1"}]), [])

    assert result["status"] == "skipped"


def test_csv_file_keeps_values_as_written():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "data.csv"
        path.write_text(
            "Age,Gender\n007,Male\n12.5,Female\n",
            encoding="utf-8",
        )

        result = validate_file_against_schema(str(path), SCHEMA)

    assert result["total_rows"] == 2
    assert result["valid_rows"] == 1
    assert result["row_issues"][0]["row"] == 2
    assert result["row_issues"][0]["check"] == "type"
