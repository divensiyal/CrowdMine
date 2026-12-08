import numpy as np
import pandas as pd

from app.services.ai_validation.categorical_anomaly import string_similarity
from app.services.ai_validation.framework import run_validation_on_table


CITIES = {"India": ["Mumbai", "Pune", "Delhi"], "USA": ["Boston", "Austin"], "UK": ["London", "Leeds"]}
CURRENCY = {"India": "INR", "USA": "USD", "UK": "GBP"}
TYPICAL_INCOME = {
    "Mumbai": 90000, "Pune": 40000, "Delhi": 60000, "Boston": 120000,
    "Austin": 100000, "London": 110000, "Leeds": 70000,
}


def _customers(count=300, seed=1):
    rng = np.random.default_rng(seed)
    rows = []

    for index in range(count):
        country = str(rng.choice(["India", "USA", "UK"], p=[0.6, 0.2, 0.2]))
        city = str(rng.choice(CITIES[country]))
        rows.append({
            "customer_id": str(index + 1),
            "country": country,
            "currency": CURRENCY[country],
            "city": city,
            "gender": str(rng.choice(["Male", "Female"])),
            "income": f"{rng.normal(TYPICAL_INCOME[city], TYPICAL_INCOME[city] * 0.08):.0f}",
        })

    return rows


def _findings(rows, check=None):
    report = run_validation_on_table(pd.DataFrame(rows, dtype=str), [])

    return [
        finding for finding in report["findings"]
        if finding["method"] == "categorical_anomaly"
        and (check is None or finding["check"] == check)
    ]


def _rows(findings):
    return {finding["row"] for finding in findings}


def test_similarity_scores():
    assert round(string_similarity("femal", "female"), 2) == 0.83
    assert string_similarity("mlae", "male") == 0.75
    assert round(string_similarity("male", "female"), 2) == 0.67


def test_clean_data_has_no_categorical_findings():
    assert _findings(_customers()) == []


def test_typos_and_case_variants_are_flagged():
    rows = _customers()
    rows[0]["gender"] = "Femal"
    rows[1]["gender"] = "female"

    findings = _findings(rows, "category_typo")

    assert _rows(findings) == {1, 2}
    assert all(finding["score_type"] == "string_similarity" for finding in findings)
    assert "misspelling of 'Female'" in findings[0]["message"]


def test_short_values_are_not_called_typos():
    rows = _customers()
    for row in rows:
        row["gender"] = "M" if row["gender"] == "Male" else "F"
    rows[0]["gender"] = "X"

    assert _findings(rows, "category_typo") == []


def test_rare_combination_is_flagged_even_when_repeated():
    rows = _customers()
    india = [index for index, row in enumerate(rows) if row["country"] == "India"]
    for index in india[:2]:
        rows[index]["currency"] = "USD"

    findings = _findings(rows, "category_combination")
    planted = {index + 1 for index in india[:2]}

    assert planted <= _rows(findings)
    assert _rows(findings) == planted
    assert all(finding["score"] <= 0.1 for finding in findings)


def test_number_unusual_for_its_category_is_flagged():
    rows = _customers()
    pune = [index for index, row in enumerate(rows) if row["city"] == "Pune"]
    rows[pune[0]]["income"] = "88000"

    findings = _findings(rows, "category_group_deviation")

    assert _rows(findings) == {pune[0] + 1}
    assert findings[0]["field"] == "income by city"


def test_boolean_columns_are_covered():
    rows = _customers()
    for row in rows:
        row["newsletter"] = "yes" if row["gender"] == "Male" else "no"

    report = run_validation_on_table(pd.DataFrame(rows, dtype=str), [])
    uncovered = {item["column"] for item in report["strategies"]["uncovered_columns"]}

    assert "newsletter" not in uncovered


def test_small_file_falls_back_with_reason():
    report = run_validation_on_table(pd.DataFrame(_customers(10), dtype=str), [])
    not_applied = {item["validator"]: item["reason"] for item in report["strategies"]["not_applied"]}

    assert not_applied["categorical_anomaly"].startswith("Only 10 rows")
