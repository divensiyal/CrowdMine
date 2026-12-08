# CrowdMine validation evaluation (AI without relationship features)

Synthetic customer datasets: 500 rows each, 50 rows with one injected error (5 per error type), 450 clean rows. Averaged over 30 held-out datasets (seeds 1000-1029, not used during development; mean ± standard deviation).

A row counts as flagged by the rules when it has a `fail`, and by the AI when it has a `review` finding. The baseline is a non-AI per-column box-plot rule (outside Q1 - 1.5·IQR to Q3 + 1.5·IQR).

## Overall (row level)

| Method | Precision | Recall | F1 | False positives (of 450 clean rows) |
|---|---|---|---|---|
| Rules only | 1.000 ± 0.000 | 0.500 ± 0.000 | 0.667 ± 0.000 | 0.0 |
| AI: Isolation Forest part only | 0.984 ± 0.036 | 0.236 ± 0.078 | 0.374 ± 0.102 | 0.2 |
| AI only (full numeric_anomaly validator) | 0.984 ± 0.036 | 0.236 ± 0.078 | 0.374 ± 0.102 | 0.2 |
| Baseline only (per-column IQR) | 0.712 ± 0.143 | 0.513 ± 0.018 | 0.589 ± 0.048 | 12.3 |
| Rules + AI | 0.993 ± 0.014 | 0.647 ± 0.045 | 0.782 ± 0.032 | 0.2 |
| Rules + Baseline | 0.788 ± 0.120 | 0.805 ± 0.010 | 0.791 ± 0.063 | 12.3 |

## Detection rate by error type

| Error type | Group | Rules only | AI: Isolation Forest part only | AI only (full numeric_anomaly validator) | Baseline only (per-column IQR) | Rules + AI | Rules + Baseline |
|---|---|---|---|---|---|---|---|
| age_out_of_range | rule_violation | 100% | 70% | 70% | 100% | 100% | 100% |
| income_as_text | rule_violation | 100% | 0% | 0% | 3% | 100% | 100% |
| missing_required_spend | rule_violation | 100% | 0% | 0% | 1% | 100% | 100% |
| invalid_gender | rule_violation | 100% | 0% | 0% | 5% | 100% | 100% |
| rating_out_of_range | rule_violation | 100% | 19% | 19% | 100% | 100% | 100% |
| income_extra_zero | plausible_error | 0% | 73% | 73% | 100% | 73% | 100% |
| spend_in_thousands | plausible_error | 0% | 2% | 2% | 100% | 2% | 100% |
| low_income_high_spend | plausible_error | 0% | 0% | 0% | 1% | 0% | 1% |
| extreme_visits | plausible_error | 0% | 72% | 72% | 100% | 72% | 100% |
| income_off_by_15_percent | subtle_error | 0% | 0% | 0% | 4% | 0% | 4% |
