import io
import json

import pandas as pd

from app.processing.pipeline import process_file, process_records
from app.services.file_parser import FileParseError, parse_file
from app.services.schema_validation import (
    FieldError,
    normalize_name,
    validate_records,
    validate_value,
)

import pytest


SCHEMA = [
    {"field_name": "full_name", "data_type": "text", "is_required": True,
     "min_value": 2, "max_value": 40},
    {"field_name": "age", "data_type": "integer", "is_required": True,
     "min_value": 0, "max_value": 120},
    {"field_name": "email", "data_type": "email", "is_required": True},
    {"field_name": "city", "data_type": "text", "is_required": False,
     "allowed_values": json.dumps(["Bangalore", "Mumbai"])},
    {"field_name": "visited", "data_type": "date", "is_required": False},
    {"field_name": "subscribed", "data_type": "boolean", "is_required": False},
    {"field_name": "website", "data_type": "url", "is_required": False},
]


def test_normalize_name_matches_standardization_rules():
    assert normalize_name(" Full_Name ") == "full name"
    assert normalize_name("full-name") == "full name"


@pytest.mark.parametrize("field, raw, expected", [
    ({"data_type": "number"}, "3.50", 3.5),
    ({"data_type": "number"}, "1,200", 1200),
    ({"data_type": "integer"}, "42", 42),
    ({"data_type": "boolean"}, "Yes", True),
    ({"data_type": "boolean"}, "0", False),
    ({"data_type": "date"}, "31/01/2026", "2026-01-31"),
    ({"data_type": "date"}, "2026-01-31", "2026-01-31"),
    ({"data_type": "email"}, "A@B.COM", "a@b.com"),
    ({"data_type": "text", "allowed_values": '["Bangalore"]'},
     "bangalore", "Bangalore"),
])
def test_validate_value_converts(field, raw, expected):
    assert validate_value(field, raw) == expected


@pytest.mark.parametrize("field, raw", [
    ({"data_type": "number"}, "abc"),
    ({"data_type": "integer"}, "4.5"),
    ({"data_type": "number", "min_value": 0}, "-1"),
    ({"data_type": "boolean"}, "maybe"),
    ({"data_type": "date"}, "not a date"),
    ({"data_type": "url"}, "example.com"),
    ({"data_type": "email"}, "nope"),
    ({"data_type": "text", "max_value": 3}, "toolong"),
    ({"data_type": "text", "allowed_values": '["A", "B"]'}, "C"),
])
def test_validate_value_rejects(field, raw):
    with pytest.raises(FieldError):
        validate_value(field, raw)


def test_validate_records_reports_row_errors():
    records = [
        {"full_name": "Asha Rao", "age": "29", "email": "asha@x.com",
         "city": "mumbai", "visited": "2026-03-01", "subscribed": "yes",
         "website": "https://asha.dev"},
        {"full_name": "Bo", "age": "200", "email": "bo@x.com"},
        {"full_name": "Chen", "age": "40", "email": None},
    ]
    columns = list(records[0].keys())

    result = validate_records(records, columns, SCHEMA)

    assert result["valid_records"] == 1
    assert result["invalid_records"] == 2
    assert result["clean_records"][0]["city"] == "Mumbai"
    assert result["clean_records"][0]["age"] == 29

    errors = {(e["row"], e["field"]) for e in result["row_errors"]}
    assert (2, "age") in errors
    assert (3, "email") in errors


def test_pipeline_flags_missing_required_columns():
    report, clean = process_records(
        ["full_name", "age"],
        [{"full_name": "Asha", "age": 30}],
        SCHEMA,
    )

    assert report["valid"] is False
    assert clean == []
    assert report["compatibility"]["missing_required_columns"] == ["email"]


def test_pipeline_on_csv_with_messy_headers(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text(
        "Full Name, AGE ,Email,Extra\n"
        "  Asha   Rao ,29,asha@x.com,1\n"
        "Asha Rao,29,asha@x.com,2\n"
        "Chen,abc,chen@x.com,3\n"
    )

    report, clean = process_file(str(path), SCHEMA)

    assert report["valid"] is True
    assert report["summary"]["valid_records"] == 2
    assert report["summary"]["invalid_records"] == 1
    assert report["summary"]["duplicate_records"] == 1
    assert report["compatibility"]["extra_columns"] == ["Extra"]
    assert clean[0]["full_name"] == "Asha Rao"
    assert 0 < report["quality"]["quality_score"] < 1


def test_parse_excel_and_json(tmp_path):
    xlsx = tmp_path / "data.xlsx"
    pd.DataFrame([{"full_name": "Asha", "age": 29, "email": "a@x.com"}]) \
        .to_excel(xlsx, index=False)

    columns, records = parse_file(str(xlsx))
    assert columns == ["full_name", "age", "email"]
    assert records[0]["age"] == 29

    js = tmp_path / "data.json"
    js.write_text(json.dumps({"records": [{"full_name": "Asha"}]}))
    columns, records = parse_file(str(js))
    assert records == [{"full_name": "Asha"}]


def test_parse_rejects_bad_files(tmp_path):
    empty = tmp_path / "empty.csv"
    empty.write_text("")

    with pytest.raises(FileParseError):
        parse_file(str(empty))

    bad_json = tmp_path / "bad.json"
    bad_json.write_text('{"not": "a list"}')

    with pytest.raises(FileParseError):
        parse_file(str(bad_json))
