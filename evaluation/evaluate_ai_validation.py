"""
Evaluation of CrowdMine's validation methods on labelled synthetic data.

Run from the backend folder:
    python -m evaluation.evaluate_ai_validation

Add --no-relationships to evaluate the AI without relationship features
(the first version), saved to evaluation/results_v1_no_relationships.md.

It generates customer datasets with known (injected) errors, runs each
validation method, and measures precision, recall and F1 against the
known labels. Results are printed and saved to evaluation/results.md.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, precision_score, recall_score

from app.services.ai_validation import numeric_anomaly
from app.services.ai_validation.framework import run_validation_on_table
from app.services.ai_validation.numeric_anomaly import NumericAnomalyValidator
from app.services.ai_validation.profiler import profile_table
from app.services.schema_validation import parse_value


OUTPUT_DIR = Path(__file__).parent

ROWS = 500
ERRORS_PER_TYPE = 5
RUNS = 30

# Seeds 0-29 were used while developing the validator (choosing the
# relationship threshold), so reported results use different, unseen
# datasets to avoid grading the method on data it was tuned on.
SEED_OFFSET = 1000


SCHEMA = [
    {"field_name": "age", "data_type": "integer", "is_required": True,
     "min_value": 18, "max_value": 80, "allowed_values": None},
    {"field_name": "monthly_income", "data_type": "number", "is_required": True,
     "min_value": 0, "max_value": None, "allowed_values": None},
    {"field_name": "monthly_spend", "data_type": "number", "is_required": True,
     "min_value": 0, "max_value": None, "allowed_values": None},
    {"field_name": "visits_per_month", "data_type": "integer", "is_required": True,
     "min_value": 0, "max_value": 60, "allowed_values": None},
    {"field_name": "satisfaction", "data_type": "integer", "is_required": True,
     "min_value": 1, "max_value": 5, "allowed_values": None},
    {"field_name": "gender", "data_type": "string", "is_required": True,
     "min_value": None, "max_value": None,
     "allowed_values": ["Male", "Female", "Other"]},
]

INCOME_MEAN = 55000
INCOME_SD = 15000
SPEND_RATIO = 0.3


# ---------------------------------------------------------------------------
# 1. Generate realistic "clean" customer records
# ---------------------------------------------------------------------------

def generate_clean_rows(rng: np.random.Generator, count: int) -> list[dict]:
    rows = []

    for index in range(count):
        age = int(np.clip(rng.normal(38, 11), 18, 75))
        income = float(np.clip(rng.normal(INCOME_MEAN, INCOME_SD), 15000, None))
        # Spending rises with income, as in real customer data.
        spend = float(max(SPEND_RATIO * income + rng.normal(0, 2000), 500))
        visits = int(min(rng.poisson(4 + spend / 4000), 40))
        satisfaction = int(rng.choice([1, 2, 3, 4, 5], p=[0.05, 0.1, 0.25, 0.35, 0.25]))
        gender = str(rng.choice(["Male", "Female", "Other"], p=[0.48, 0.48, 0.04]))

        rows.append({
            "customer_id": str(index + 1),
            "age": str(age),
            "monthly_income": f"{income:.0f}",
            "monthly_spend": f"{spend:.0f}",
            "visits_per_month": str(visits),
            "satisfaction": str(satisfaction),
            "gender": gender,
        })

    return rows


# ---------------------------------------------------------------------------
# 2. Error types. Each one changes a clean row in place.
# ---------------------------------------------------------------------------

def _number(row, field):
    return float(row[field])


ERROR_TYPES = {
    # Group A: break a declared schema rule.
    "age_out_of_range": ("rule_violation", lambda row, rng: row.update(age="150")),
    "income_as_text": ("rule_violation", lambda row, rng: row.update(monthly_income="fifty thousand")),
    "missing_required_spend": ("rule_violation", lambda row, rng: row.update(monthly_spend="")),
    "invalid_gender": ("rule_violation", lambda row, rng: row.update(gender="Unknown")),
    "rating_out_of_range": ("rule_violation", lambda row, rng: row.update(satisfaction="9")),

    # Group B: every value still passes the rules, but the record is wrong.
    "income_extra_zero": ("plausible_error", lambda row, rng: row.update(
        monthly_income=f"{_number(row, 'monthly_income') * 10:.0f}")),
    "spend_in_thousands": ("plausible_error", lambda row, rng: row.update(
        monthly_spend=f"{_number(row, 'monthly_spend') / 1000:.1f}")),
    "low_income_high_spend": ("plausible_error", lambda row, rng: row.update(
        # Each value alone is within 2 standard deviations of normal;
        # only the combination is inconsistent. Values vary per row so
        # the injected rows are not identical copies of each other.
        monthly_income=f"{rng.uniform(INCOME_MEAN - 2 * INCOME_SD, INCOME_MEAN - INCOME_SD):.0f}",
        monthly_spend=f"{SPEND_RATIO * rng.uniform(INCOME_MEAN + INCOME_SD, INCOME_MEAN + 2 * INCOME_SD):.0f}")),
    "extreme_visits": ("plausible_error", lambda row, rng: row.update(visits_per_month="55")),

    # Group C: small errors no method is expected to catch.
    "income_off_by_15_percent": ("subtle_error", lambda row, rng: row.update(
        monthly_income=f"{_number(row, 'monthly_income') * 1.15:.0f}")),
}


def make_labelled_dataset(seed: int):
    rng = np.random.default_rng(seed)
    rows = generate_clean_rows(rng, ROWS)

    total_errors = ERRORS_PER_TYPE * len(ERROR_TYPES)
    error_rows = rng.choice(ROWS, size=total_errors, replace=False)

    labels = ["clean"] * ROWS
    position = 0

    for error_type, (_, inject) in ERROR_TYPES.items():
        for _ in range(ERRORS_PER_TYPE):
            index = int(error_rows[position])
            inject(rows[index], rng)
            labels[index] = error_type
            position += 1

    return pd.DataFrame(rows, dtype=str), labels


# ---------------------------------------------------------------------------
# 3. The methods being compared
# ---------------------------------------------------------------------------

def _rows_flagged_by(report: dict, methods: set[str]) -> set[int]:
    return {
        finding["row"] for finding in report["findings"]
        if finding["method"] in methods and finding["status"] in ("fail", "review")
    }


def rules_and_ai_flags(table: pd.DataFrame) -> tuple[set[int], set[int], set[int]]:
    # Uses the exact same code as the /api/ai-validation/ endpoint.
    report = run_validation_on_table(table, SCHEMA)

    rule_rows = _rows_flagged_by(report, {"schema_rules"})
    isolation_forest_rows = _rows_flagged_by(report, {"isolation_forest"})
    ai_rows = _rows_flagged_by(report, {"isolation_forest", "relationship_model"})

    return rule_rows, isolation_forest_rows, ai_rows


def univariate_iqr_flags(table: pd.DataFrame) -> set[int]:
    # Non-AI baseline: the textbook box-plot rule applied to each numeric
    # column on its own (same columns the AI uses).
    profile = profile_table(table, SCHEMA)
    columns = NumericAnomalyValidator().applicable_columns(profile)

    flagged = set()

    for column in columns:
        values = np.array([
            parse_value(value, "number")[0] if parse_value(value, "number")[1] is None else np.nan
            for value in table[column]
        ], dtype=float)

        q1, q3 = np.nanpercentile(values, [25, 75])
        low, high = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)

        for index, value in enumerate(values):
            if not np.isnan(value) and (value < low or value > high):
                flagged.add(index + 1)

    return flagged


# ---------------------------------------------------------------------------
# 4. Scoring
# ---------------------------------------------------------------------------

def metrics(labels: list[str], flagged_rows: set[int]) -> dict:
    truth = [label != "clean" for label in labels]
    predicted = [(index + 1) in flagged_rows for index in range(len(labels))]

    return {
        "precision": precision_score(truth, predicted, zero_division=0),
        "recall": recall_score(truth, predicted, zero_division=0),
        "f1": f1_score(truth, predicted, zero_division=0),
        "false_positives": sum(p and not t for t, p in zip(truth, predicted)),
    }


def detection_by_type(labels: list[str], flagged_rows: set[int]) -> dict:
    result = {}

    for error_type in ERROR_TYPES:
        rows = [index + 1 for index, label in enumerate(labels) if label == error_type]
        result[error_type] = sum(row in flagged_rows for row in rows) / len(rows)

    return result


def evaluate():
    method_names = [
        "Rules only",
        "AI: Isolation Forest part only",
        "AI only (full numeric_anomaly validator)",
        "Baseline only (per-column IQR)",
        "Rules + AI",
        "Rules + Baseline",
    ]

    all_metrics = {name: [] for name in method_names}
    all_detection = {name: [] for name in method_names}

    for seed in range(SEED_OFFSET, SEED_OFFSET + RUNS):
        table, labels = make_labelled_dataset(seed)

        rule_rows, isolation_forest_rows, ai_rows = rules_and_ai_flags(table)
        baseline_rows = univariate_iqr_flags(table)

        flags = {
            "Rules only": rule_rows,
            "AI: Isolation Forest part only": isolation_forest_rows,
            "AI only (full numeric_anomaly validator)": ai_rows,
            "Baseline only (per-column IQR)": baseline_rows,
            "Rules + AI": rule_rows | ai_rows,
            "Rules + Baseline": rule_rows | baseline_rows,
        }

        for name in method_names:
            all_metrics[name].append(metrics(labels, flags[name]))
            all_detection[name].append(detection_by_type(labels, flags[name]))

    return method_names, all_metrics, all_detection


# ---------------------------------------------------------------------------
# 5. Reporting
# ---------------------------------------------------------------------------

def _mean_sd(values) -> str:
    return f"{np.mean(values):.3f} ± {np.std(values):.3f}"


def build_report(method_names, all_metrics, all_detection) -> str:
    clean_rows = ROWS - ERRORS_PER_TYPE * len(ERROR_TYPES)

    lines = [
        "# CrowdMine validation evaluation",
        "",
        f"Synthetic customer datasets: {ROWS} rows each, "
        f"{ERRORS_PER_TYPE * len(ERROR_TYPES)} rows with one injected error "
        f"({ERRORS_PER_TYPE} per error type), {clean_rows} clean rows. "
        f"Averaged over {RUNS} held-out datasets (seeds {SEED_OFFSET}-"
        f"{SEED_OFFSET + RUNS - 1}, not used during development; "
        "mean ± standard deviation).",
        "",
        "A row counts as flagged by the rules when it has a `fail`, and by the AI "
        "when it has a `review` finding. The baseline is a non-AI per-column "
        "box-plot rule (outside Q1 - 1.5·IQR to Q3 + 1.5·IQR).",
        "",
        "## Overall (row level)",
        "",
        "| Method | Precision | Recall | F1 | False positives (of "
        f"{clean_rows} clean rows) |",
        "|---|---|---|---|---|",
    ]

    for name in method_names:
        runs = all_metrics[name]
        lines.append(
            f"| {name} | {_mean_sd([r['precision'] for r in runs])} "
            f"| {_mean_sd([r['recall'] for r in runs])} "
            f"| {_mean_sd([r['f1'] for r in runs])} "
            f"| {np.mean([r['false_positives'] for r in runs]):.1f} |"
        )

    lines += [
        "",
        "## Detection rate by error type",
        "",
        "| Error type | Group | " + " | ".join(method_names) + " |",
        "|---|---|" + "---|" * len(method_names),
    ]

    for error_type, (group, _) in ERROR_TYPES.items():
        cells = [
            f"{np.mean([run[error_type] for run in all_detection[name]]) * 100:.0f}%"
            for name in method_names
        ]
        lines.append(f"| {error_type} | {group} | " + " | ".join(cells) + " |")

    return "\n".join(lines) + "\n"


def save_demo_files():
    # One labelled dataset for demonstrations in Swagger. Upload
    # demo_customers.csv; demo_labels.csv says which rows were altered.
    table, labels = make_labelled_dataset(seed=0)

    table.to_csv(OUTPUT_DIR / "demo_customers.csv", index=False)
    pd.DataFrame({
        "row": range(1, len(labels) + 1),
        "customer_id": table["customer_id"],
        "label": labels,
    }).to_csv(OUTPUT_DIR / "demo_labels.csv", index=False)

    (OUTPUT_DIR / "demo_schema.json").write_text(
        json.dumps(SCHEMA, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    if "--no-relationships" in sys.argv:
        # Turns off relationship features so the first version of the
        # AI can be compared on exactly the same datasets.
        numeric_anomaly.MAX_RELATIONSHIPS = 0
        output_file = "results_v1_no_relationships.md"
        title = "(AI without relationship features)"
    else:
        output_file = "results.md"
        title = "(AI with relationship features)"

    report = build_report(*evaluate()).replace(
        "# CrowdMine validation evaluation",
        f"# CrowdMine validation evaluation {title}",
        1,
    )
    (OUTPUT_DIR / output_file).write_text(report, encoding="utf-8")
    save_demo_files()
    print(report)
