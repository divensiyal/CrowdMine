# CrowdMine AI validation benchmark (fresh held-out runs, seeds 600-619)

Each dataset: a random sample with errors planted in 10% of rows (evenly across its error types), averaged over 20 runs (seeds 600-619). No schema rules are used, so this measures the AI validators alone. A row counts as flagged by the AI when any AI validator gives it a `review` or `fail`.

## Overall

| Dataset | Data type | Source | AI precision | AI recall | AI F1 | AI false alarms per 100 clean rows | Baseline | Baseline F1 | Baseline false alarms per 100 |
|---|---|---|---|---|---|---|---|---|---|
| Wine | numeric | real | 0.95 | 0.33 | 0.48 ± 0.11 | 0.2 | box-plot rule per column | 0.43 ± 0.05 | 9.4 |
| Breast cancer | numeric | real | 0.34 | 0.25 | 0.29 ± 0.07 | 5.4 | box-plot rule per column | 0.28 ± 0.02 | 30.0 |
| Diabetes | numeric | real | 0.91 | 0.52 | 0.66 ± 0.05 | 0.6 | box-plot rule per column | 0.45 ± 0.03 | 7.0 |
| California housing | numeric | real | 0.75 | 0.46 | 0.57 ± 0.04 | 1.7 | box-plot rule per column | 0.35 ± 0.02 | 17.8 |
| Customers | numeric | generated | 0.99 | 0.74 | 0.85 ± 0.02 | 0.1 | box-plot rule per column | 0.52 ± 0.05 | 4.1 |
| Adult census | categorical + numeric | real | 0.75 | 0.72 | 0.73 ± 0.03 | 2.8 | rare values + box-plot rule | 0.29 ± 0.02 | 43.6 |
| Customers by country | categorical + numeric | generated | 0.79 | 0.94 | 0.85 ± 0.03 | 2.9 | rare values + box-plot rule | 0.75 ± 0.00 | 0.0 |
| 20 Newsgroups (sci.space) | text | real | 0.76 | 0.81 | 0.78 ± 0.04 | 2.9 | length outliers + exact duplicates | 0.71 ± 0.03 | 0.5 |
| Phone reviews | text | generated | 1.00 | 1.00 | 1.00 ± 0.00 | 0.0 | length outliers + exact duplicates | 0.85 ± 0.02 | 0.7 |
| Orders | IDs, codes, dates | generated | 0.90 | 1.00 | 0.95 ± 0.05 | 1.3 | duplicate IDs + date box-plot rule | 0.51 ± 0.02 | 1.2 |
| Handwritten digits | images | real | 0.97 | 0.98 | 0.97 ± 0.02 | 0.4 | file integrity only | 0.39 ± 0.00 | 0.0 |
| Olivetti faces | images | real | 1.00 | 0.98 | 0.99 ± 0.01 | 0.0 | file integrity only | 0.39 ± 0.00 | 0.0 |
| Product photos | images | generated | 0.94 | 0.99 | 0.96 ± 0.03 | 0.8 | file integrity only | 0.32 ± 0.00 | 0.0 |

## Detection rate by error type

**Wine**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 57% | 100% |
| shifted_15_percent | 14% | 10% |
| value_from_other_row | 9% | 8% |
| wrong_units | 44% | 69% |

**Breast cancer**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 27% | 98% |
| shifted_15_percent | 19% | 31% |
| value_from_other_row | 26% | 38% |
| wrong_units | 29% | 66% |

**Diabetes**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 76% | 100% |
| shifted_15_percent | 47% | 7% |
| value_from_other_row | 6% | 5% |
| wrong_units | 80% | 78% |

**California housing**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 72% | 100% |
| shifted_15_percent | 45% | 36% |
| value_from_other_row | 5% | 20% |
| wrong_units | 60% | 68% |

**Customers**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 92% | 100% |
| shifted_15_percent | 95% | 9% |
| value_from_other_row | 7% | 3% |
| wrong_units | 100% | 70% |

**Adult census**

| Error type | AI | Baseline |
|---|---|---|
| category_case_variant | 100% | 100% |
| category_typo | 94% | 100% |
| impossible_combination | 46% | 53% |
| number_wrong_for_category | 27% | 61% |
| numeric_extra_zero | 91% | 100% |

**Customers by country**

| Error type | AI | Baseline |
|---|---|---|
| category_case_variant | 100% | 100% |
| category_typo | 88% | 100% |
| impossible_combination | 97% | 0% |
| number_wrong_for_category | 83% | 0% |
| numeric_extra_zero | 100% | 100% |

**20 Newsgroups (sci.space)**

| Error type | AI | Baseline |
|---|---|---|
| broken_encoding | 100% | 0% |
| copied_text | 96% | 96% |
| keyboard_mash | 100% | 90% |
| off_topic_text | 7% | 1% |
| truncated_text | 100% | 100% |

**Phone reviews**

| Error type | AI | Baseline |
|---|---|---|
| broken_encoding | 100% | 0% |
| copied_text | 99% | 99% |
| keyboard_mash | 100% | 100% |
| off_topic_text | 100% | 92% |
| truncated_text | 100% | 100% |

**Orders**

| Error type | AI | Baseline |
|---|---|---|
| colour_wrong_format | 100% | 2% |
| duplicate_id | 98% | 98% |
| future_date | 100% | 100% |
| id_wrong_format | 100% | 3% |
| phone_wrong_format | 100% | 1% |
| phone_wrong_length | 100% | 0% |
| placeholder_date | 100% | 100% |
| purchase_before_signup | 100% | 0% |

**Handwritten digits**

| Error type | AI | Baseline |
|---|---|---|
| blurred | 99% | 0% |
| copied_image | 91% | 0% |
| corrupted | 100% | 100% |
| darkened | 100% | 0% |
| foreign_image | 100% | 0% |
| missing_image | 100% | 100% |
| shrunk | 100% | 0% |

**Olivetti faces**

| Error type | AI | Baseline |
|---|---|---|
| blurred | 100% | 0% |
| copied_image | 87% | 0% |
| corrupted | 100% | 100% |
| darkened | 100% | 0% |
| foreign_image | 100% | 0% |
| missing_image | 100% | 100% |
| shrunk | 100% | 0% |

**Product photos**

| Error type | AI | Baseline |
|---|---|---|
| blurred | 100% | 0% |
| copied_image | 92% | 0% |
| corrupted | 100% | 100% |
| darkened | 100% | 0% |
| foreign_image | 100% | 0% |
| missing_image | 100% | 100% |
| shrunk | 100% | 0% |

