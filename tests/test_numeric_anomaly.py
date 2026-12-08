import numpy as np
import pandas as pd

from app.services.ai_validation.framework import run_validation_on_table
from app.services.ai_validation.numeric_anomaly import NumericAnomalyValidator
from app.services.ai_validation.profiler import profile_table


SCHEMA = [{
    "field_name": "age",
    "data_type": "integer",
    "is_required": True,
    "min_value": 18,
    "max_value": 100,
    "allowed_values": None,
}]

# Rows 51-53 are planted anomalies. Row 51 passes every schema rule,
# so only the anomaly detector can catch it.
PLANTED = [
    {"customer_id": "51", "age": "95", "monthly_income": "5000", "visits_per_month": "6"},
    {"customer_id": "52", "age": "30", "monthly_income": "400000", "visits_per_month": "5"},
    {"customer_id": "53", "age": "abc", "monthly_income": "48000", "visits_per_month": "40"},
]


def _customers(count, seed=7):
    rng = np.random.default_rng(seed)

    return [
        {
            "customer_id": str(index + 1),
            "age": str(int(rng.normal(35, 8))),
            "monthly_income": str(int(rng.normal(50000, 10000))),
            "visits_per_month": str(int(rng.normal(6, 2))),
        }
        for index in range(count)
    ]


def _review_rows(report):
    return {
        finding["row"]
        for finding in report["findings"]
        if finding["method"] in ("isolation_forest", "relationship_model")
    }


def test_planted_anomalies_are_flagged_for_review():
    table = pd.DataFrame(_customers(50) + PLANTED, dtype=str)
    report = run_validation_on_table(table, SCHEMA)

    assert {51, 52, 53} <= _review_rows(report)
    # At most a couple of normal rows may be flagged by mistake.
    assert len(_review_rows(report) - {51, 52, 53}) <= 2


def test_findings_are_reviews_not_failures():
    table = pd.DataFrame(_customers(50) + PLANTED, dtype=str)
    report = run_validation_on_table(table, SCHEMA)

    for finding in report["findings"]:
        if finding["method"] == "isolation_forest":
            assert finding["status"] == "review"
            assert finding["score_type"] == "anomaly_score"
            assert 0 < finding["score"] <= 1

        if finding["method"] == "relationship_model":
            assert finding["status"] == "review"
            assert finding["score_type"] == "relationship_deviation"
            assert finding["score"] > 3


def test_broken_relationship_is_flagged():
    # Spend normally rises with income. Row 61 has a low income but a
    # high spend; each value alone is within the normal range.
    rng = np.random.default_rng(3)
    rows = []

    for index in range(60):
        income = rng.normal(50000, 10000)
        rows.append({
            "monthly_income": f"{income:.0f}",
            "monthly_spend": f"{0.3 * income + rng.normal(0, 1000):.0f}",
        })

    rows.append({"monthly_income": "35000", "monthly_spend": "19500"})

    report = run_validation_on_table(pd.DataFrame(rows, dtype=str), [])
    relationship_rows = {
        finding["row"]
        for finding in report["findings"]
        if finding["method"] == "relationship_model"
    }

    assert 61 in relationship_rows
    assert len(relationship_rows) <= 2


def test_identifier_column_is_not_used():
    table = pd.DataFrame(_customers(50), dtype=str)
    profile = profile_table(table, SCHEMA)

    columns = NumericAnomalyValidator().applicable_columns(profile)

    assert "customer_id" not in columns
    assert columns == ["age", "monthly_income", "visits_per_month"]


def test_constant_column_is_not_used():
    rows = _customers(30)
    for row in rows:
        row["country_code"] = "91"

    profile = profile_table(pd.DataFrame(rows, dtype=str), [])

    assert "country_code" not in NumericAnomalyValidator().applicable_columns(profile)


def test_small_file_falls_back_with_reason():
    table = pd.DataFrame(_customers(10), dtype=str)
    report = run_validation_on_table(table, SCHEMA)

    # Built-in knowledge still runs; the numeric validator does not.
    assert "numeric_anomaly" not in {item["validator"] for item in report["strategies"]["applied"]}
    assert report["strategies"]["not_applied"][0]["reason"].startswith("Only 10 rows")
    assert "knowledge_priors" in {item["validator"] for item in report["strategies"]["applied"]}


def test_same_file_gives_same_result():
    table = pd.DataFrame(_customers(50) + PLANTED, dtype=str)

    first = run_validation_on_table(table, SCHEMA)
    second = run_validation_on_table(table, SCHEMA)

    assert first["findings"] == second["findings"]
