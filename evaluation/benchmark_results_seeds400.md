# CrowdMine AI validation benchmark (fresh held-out runs, seeds 400-419)

Each dataset: a random sample with errors planted in 10% of rows (evenly across its error types), averaged over 20 runs (seeds 400-419). No schema rules are used, so this measures the AI validators alone. A row counts as flagged by the AI when any AI validator gives it a `review` or `fail`.

## Overall

| Dataset | Data type | Source | AI precision | AI recall | AI F1 | AI false alarms per 100 clean rows | Baseline | Baseline F1 | Baseline false alarms per 100 |
|---|---|---|---|---|---|---|---|---|---|
| Wine | numeric | real | 0.57 | 0.43 | 0.48 ± 0.10 | 3.8 | box-plot rule per column | 0.43 ± 0.06 | 9.2 |
| Breast cancer | numeric | real | 0.26 | 0.27 | 0.26 ± 0.04 | 8.4 | box-plot rule per column | 0.27 ± 0.02 | 29.9 |
| Diabetes | numeric | real | 0.74 | 0.50 | 0.60 ± 0.06 | 2.0 | box-plot rule per column | 0.46 ± 0.03 | 7.1 |
| California housing | numeric | real | 0.73 | 0.48 | 0.58 ± 0.06 | 1.9 | box-plot rule per column | 0.36 ± 0.02 | 17.9 |
| Customers | numeric | generated | 0.88 | 0.76 | 0.81 ± 0.03 | 1.2 | box-plot rule per column | 0.51 ± 0.04 | 4.5 |
| Adult census | categorical + numeric | real | 0.74 | 0.71 | 0.73 ± 0.04 | 2.8 | rare values + box-plot rule | 0.28 ± 0.01 | 44.5 |
| Customers by country | categorical + numeric | generated | 0.79 | 0.93 | 0.85 ± 0.05 | 2.9 | rare values + box-plot rule | 0.75 ± 0.00 | 0.0 |
| 20 Newsgroups (sci.space) | text | real | 0.75 | 0.81 | 0.78 ± 0.02 | 3.1 | length outliers + exact duplicates | 0.71 ± 0.02 | 0.5 |
| Phone reviews | text | generated | 1.00 | 0.99 | 0.99 ± 0.01 | 0.1 | length outliers + exact duplicates | 0.85 ± 0.02 | 0.5 |
| Orders | IDs, codes, dates | generated | 0.92 | 1.00 | 0.96 ± 0.03 | 1.1 | duplicate IDs + date box-plot rule | 0.51 ± 0.02 | 1.2 |
| Handwritten digits | images | real | 0.97 | 0.99 | 0.98 ± 0.02 | 0.4 | file integrity only | 0.39 ± 0.00 | 0.0 |
| Olivetti faces | images | real | 1.00 | 0.98 | 0.99 ± 0.01 | 0.0 | file integrity only | 0.39 ± 0.00 | 0.0 |
| Product photos | images | generated | 0.97 | 1.00 | 0.98 ± 0.02 | 0.4 | file integrity only | 0.32 ± 0.00 | 0.0 |

## Detection rate by error type

**Wine**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 61% | 99% |
| shifted_15_percent | 14% | 12% |
| value_from_other_row | 14% | 8% |
| wrong_units | 71% | 67% |

**Breast cancer**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 32% | 98% |
| shifted_15_percent | 24% | 32% |
| value_from_other_row | 24% | 32% |
| wrong_units | 26% | 62% |

**Diabetes**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 64% | 100% |
| shifted_15_percent | 47% | 10% |
| value_from_other_row | 7% | 8% |
| wrong_units | 83% | 80% |

**California housing**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 65% | 99% |
| shifted_15_percent | 47% | 38% |
| value_from_other_row | 7% | 20% |
| wrong_units | 71% | 72% |

**Customers**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 95% | 100% |
| shifted_15_percent | 95% | 8% |
| value_from_other_row | 8% | 5% |
| wrong_units | 100% | 73% |

**Adult census**

| Error type | AI | Baseline |
|---|---|---|
| category_case_variant | 100% | 100% |
| category_typo | 92% | 100% |
| impossible_combination | 46% | 50% |
| number_wrong_for_category | 24% | 60% |
| numeric_extra_zero | 94% | 100% |

**Customers by country**

| Error type | AI | Baseline |
|---|---|---|
| category_case_variant | 100% | 100% |
| category_typo | 87% | 100% |
| impossible_combination | 95% | 0% |
| number_wrong_for_category | 83% | 0% |
| numeric_extra_zero | 100% | 100% |

**20 Newsgroups (sci.space)**

| Error type | AI | Baseline |
|---|---|---|
| broken_encoding | 100% | 0% |
| copied_text | 97% | 95% |
| keyboard_mash | 100% | 93% |
| off_topic_text | 7% | 0% |
| truncated_text | 100% | 100% |

**Phone reviews**

| Error type | AI | Baseline |
|---|---|---|
| broken_encoding | 100% | 0% |
| copied_text | 96% | 96% |
| keyboard_mash | 100% | 100% |
| off_topic_text | 100% | 91% |
| truncated_text | 100% | 100% |

**Orders**

| Error type | AI | Baseline |
|---|---|---|
| colour_wrong_format | 100% | 3% |
| duplicate_id | 99% | 99% |
| future_date | 100% | 100% |
| id_wrong_format | 100% | 1% |
| phone_wrong_format | 100% | 3% |
| phone_wrong_length | 100% | 0% |
| placeholder_date | 100% | 100% |
| purchase_before_signup | 100% | 1% |

**Handwritten digits**

| Error type | AI | Baseline |
|---|---|---|
| blurred | 98% | 0% |
| copied_image | 94% | 0% |
| corrupted | 100% | 100% |
| darkened | 100% | 0% |
| foreign_image | 100% | 0% |
| missing_image | 100% | 100% |
| shrunk | 100% | 0% |

**Olivetti faces**

| Error type | AI | Baseline |
|---|---|---|
| blurred | 100% | 0% |
| copied_image | 88% | 0% |
| corrupted | 100% | 100% |
| darkened | 100% | 0% |
| foreign_image | 100% | 0% |
| missing_image | 100% | 100% |
| shrunk | 100% | 0% |

**Product photos**

| Error type | AI | Baseline |
|---|---|---|
| blurred | 100% | 0% |
| copied_image | 98% | 0% |
| corrupted | 100% | 100% |
| darkened | 100% | 0% |
| foreign_image | 100% | 0% |
| missing_image | 100% | 100% |
| shrunk | 100% | 0% |

