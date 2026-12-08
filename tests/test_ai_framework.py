import pandas as pd

from app.services.ai_validation.base import Validator, make_finding
from app.services.ai_validation.framework import (
    run_validation_on_table,
    select_validators,
)
from app.services.ai_validation.profiler import profile_table


TABLE = pd.DataFrame(
    {
        "customer_id": ["101", "102", "103", "104"],
        "age": ["25", "31", "47", "38"],
        "gender": ["Male", "Female", "Female", "Male"],
        "review": [
            "The product arrived late but works well",
            "Very good quality for the price paid",
            "Packaging was damaged when it arrived here",
            "Would definitely buy this again next time",
        ],
        "photo": ["a.jpg", "b.png", "c.jpg", "d.jpeg"],
        "latitude": ["12.97", "12.95", "13.01", "12.99"],
    },
    dtype=str,
)

SCHEMA = [
    {
        "field_name": "age",
        "data_type": "integer",
        "is_required": True,
        "min_value": 0,
        "max_value": 40,
        "allowed_values": None,
    },
]


class FakeNumericValidator(Validator):
    name = "fake_numeric"
    modalities = {"numeric"}

    def run(self, table, profile, context):
        return [make_finding(
            check="fake",
            status="review",
            message="test finding",
            method=self.name,
            row=1,
            score=0.5,
            score_type="anomaly_score",
        )]


class BrokenTextValidator(Validator):
    name = "broken_text"
    modalities = {"text"}

    def run(self, table, profile, context):
        raise RuntimeError("something went wrong")


class ImageValidator(Validator):
    name = "image_only"
    modalities = {"image_reference"}


def _modalities(profile):
    return {
        column["column"]: column["modality"]
        for column in profile["columns"]
    }


def test_profiler_detects_modalities():
    profile = profile_table(TABLE, SCHEMA)

    assert _modalities(profile) == {
        "customer_id": "identifier",
        "age": "numeric",
        "gender": "categorical",
        "review": "text",
        "photo": "image_reference",
        "latitude": "numeric",
    }


def test_profiler_uses_schema_and_hints():
    profile = profile_table(TABLE, SCHEMA)
    columns = {column["column"]: column for column in profile["columns"]}

    assert columns["age"]["modality_source"] == "schema"
    assert columns["latitude"]["modality_source"] == "data"
    assert columns["latitude"]["hints"] == ["latitude"]
    assert columns["age"]["numeric_summary"]["max"] == 47


def test_profiler_marks_empty_column():
    profile = profile_table(pd.DataFrame({"notes": ["", " "]}), [])

    assert profile["columns"][0]["modality"] == "empty"
    assert profile["columns"][0]["missing_rate"] == 1.0


def test_selector_explains_choices():
    profile = profile_table(TABLE, SCHEMA)
    selection = select_validators(
        profile,
        [FakeNumericValidator(), ImageValidator()],
    )

    selected = [validator.name for validator, _ in selection["selected"]]
    uncovered = {item["column"] for item in selection["uncovered"]}

    assert selected == ["fake_numeric", "image_only"]
    # Identifier columns are covered by the format validator, which is not
    # part of this selection, so they are listed as uncovered too.
    assert uncovered == {"customer_id", "gender", "review"}


def test_selector_skips_validator_with_no_matching_columns():
    profile = profile_table(TABLE[["gender"]], [])
    selection = select_validators(profile, [FakeNumericValidator()])

    assert selection["selected"] == []
    assert selection["not_applied"][0]["reason"] == "No numeric columns in this file"


def test_report_combines_rules_and_validators():
    report = run_validation_on_table(
        TABLE,
        SCHEMA,
        [FakeNumericValidator(), BrokenTextValidator()],
    )

    methods = {finding["method"] for finding in report["findings"]}
    applied = {item["validator"]: item for item in report["strategies"]["applied"]}

    # Row 3 has age 47, above the max of 40.
    assert report["summary"]["valid_rows"] == 3
    assert methods == {"schema_rules", "fake_numeric"}
    assert applied["fake_numeric"]["status"] == "completed"
    # A crashing validator is reported, not allowed to break the report.
    assert applied["broken_text"]["status"] == "error"
    # 5 warnings: columns in the file that are not in the schema.
    assert report["summary"]["findings_by_status"] == {
        "fail": 1,
        "warning": 5,
        "review": 1,
    }
