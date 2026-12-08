from datetime import date, timedelta

import numpy as np
import pandas as pd

from app.services.ai_validation.format_anomaly import (
    coarse_shape,
    general_shape,
    value_mask,
)
from app.services.ai_validation.framework import run_validation_on_table


def _orders(count=300, seed=2):
    rng = np.random.default_rng(seed)
    rows = []

    for index in range(count):
        signup = date(2022, 1, 1) + timedelta(days=int(rng.integers(0, 900)))
        rows.append({
            "order_id": f"ORD-{index + 1:05d}",
            "phone": str(int(rng.integers(6000000000, 9999999999))),
            "colour": "#" + "".join(rng.choice(list("0123456789ABCDEF"), 6)),
            "birth_date": str(date(1960, 1, 1) + timedelta(days=int(rng.integers(0, 15000)))),
            "signup_date": str(signup),
            "last_purchase": str(signup + timedelta(days=int(rng.integers(0, 300)))),
        })

    return rows


def _findings(rows, method):
    report = run_validation_on_table(pd.DataFrame(rows, dtype=str), [])
    return [finding for finding in report["findings"] if finding["method"] == method]


def _rows(findings, check=None):
    return {
        finding["row"] for finding in findings
        if check is None or finding["check"] == check
    }


def test_shapes():
    assert value_mask("AB-1234") == "AA-9999"
    assert coarse_shape("AB-1234") == "A-9"
    assert general_shape("#A1B2C3") == "#X"
    assert general_shape("red") == "X"


def test_clean_data_has_no_format_or_date_findings():
    rows = _orders()

    assert _findings(rows, "format_anomaly") == []
    assert _findings(rows, "datetime_anomaly") == []


def test_wrong_formats_are_flagged():
    rows = _orders()
    rows[3]["order_id"] = "ord1234"
    rows[20]["phone"] = "98765432"
    rows[30]["phone"] = "+91 98765 43210"
    rows[40]["colour"] = "red"

    findings = _findings(rows, "format_anomaly")

    assert _rows(findings, "format") == {4, 21, 31, 41}
    assert all(finding["score_type"] == "format_share" for finding in findings)


def test_duplicate_identifier_is_flagged():
    rows = _orders()
    rows[8]["order_id"] = rows[7]["order_id"]

    findings = [
        finding for finding in _findings(rows, "format_anomaly")
        if finding["check"] == "duplicate_identifier"
    ]

    # Only the later copy is flagged, and it names the original row.
    assert _rows(findings) == {9}
    assert "already used in row 8" in findings[0]["message"]


def test_amounts_of_a_different_length_are_not_format_problems():
    # A longer amount is just a bigger amount; how unusual it is, is
    # judged by the numeric validators, not by its number of digits.
    rng = np.random.default_rng(0)
    incomes = rng.normal(55000, 15000, 300).clip(15000)
    rows = [{"monthly_income": str(int(value))} for value in incomes]
    rows[0]["monthly_income"] = "104511"
    rows[1]["monthly_income"] = "600000"

    assert _rows(_findings(rows, "format_anomaly")) == set()


def test_codes_of_a_different_length_are_flagged():
    rng = np.random.default_rng(0)
    rows = [{"pin_code": str(int(value))} for value in rng.integers(110001, 855117, 300)]
    rows[0]["pin_code"] = "11000100"

    assert _rows(_findings(rows, "format_anomaly")) == {1}


def test_date_problems_are_flagged():
    rows = _orders()
    rows[50]["birth_date"] = "1900-01-01"
    rows[60]["birth_date"] = "2031-05-05"
    rows[70]["last_purchase"] = "2021-06-01"

    findings = _findings(rows, "datetime_anomaly")

    assert _rows(findings, "date_outlier") == {51}
    assert _rows(findings, "future_date") == {61}
    assert 71 in _rows(findings, "date_order")


def test_future_dates_are_fine_in_a_column_of_due_dates():
    today = date.today()
    rows = [
        {"due_date": str(today + timedelta(days=offset))}
        for offset in range(-30, 270)
    ]

    assert _rows(_findings(rows, "datetime_anomaly"), "future_date") == set()


def test_every_column_type_is_covered():
    rows = _orders()
    for row in rows:
        row["notes_flag"] = "yes"

    report = run_validation_on_table(pd.DataFrame(rows, dtype=str), [])

    assert report["strategies"]["uncovered_columns"] == []
