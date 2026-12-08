# CrowdMine AI validation benchmark (fresh held-out runs, seeds 300-319)

Each dataset: a random sample with errors planted in 10% of rows (evenly across its error types), averaged over 20 runs (seeds 300-319). No schema rules are used, so this measures the AI validators alone. A row counts as flagged by the AI when any AI validator gives it a `review` or `fail`.

## Overall

| Dataset | Data type | Source | AI precision | AI recall | AI F1 | AI false alarms per 100 clean rows | Baseline | Baseline F1 | Baseline false alarms per 100 |
|---|---|---|---|---|---|---|---|---|---|
| Wine | numeric | real | 0.60 | 0.39 | 0.46 ± 0.07 | 3.0 | box-plot rule per column | 0.44 ± 0.05 | 9.0 |
| Breast cancer | numeric | real | 0.21 | 0.30 | 0.25 ± 0.05 | 12.6 | box-plot rule per column | 0.28 ± 0.02 | 29.8 |
| Diabetes | numeric | real | 0.82 | 0.52 | 0.63 ± 0.05 | 1.2 | box-plot rule per column | 0.46 ± 0.03 | 7.1 |
| California housing | numeric | real | 0.70 | 0.46 | 0.55 ± 0.05 | 2.2 | box-plot rule per column | 0.35 ± 0.02 | 18.1 |
| Customers | numeric | generated | 0.98 | 0.74 | 0.85 ± 0.02 | 0.1 | box-plot rule per column | 0.51 ± 0.05 | 3.6 |
| Adult census | categorical + numeric | real | 0.75 | 0.74 | 0.74 ± 0.04 | 2.8 | rare values + box-plot rule | 0.28 ± 0.01 | 45.0 |
| Customers by country | categorical + numeric | generated | 0.80 | 0.94 | 0.86 ± 0.04 | 2.6 | rare values + box-plot rule | 0.75 ± 0.00 | 0.0 |
| 20 Newsgroups (sci.space) | text | real | 0.74 | 0.81 | 0.77 ± 0.03 | 3.2 | length outliers + exact duplicates | 0.70 ± 0.03 | 0.6 |
| Phone reviews | text | generated | 0.99 | 1.00 | 0.99 ± 0.01 | 0.1 | length outliers + exact duplicates | 0.85 ± 0.03 | 0.7 |
| Orders | IDs, codes, dates | generated | 0.88 | 1.00 | 0.93 ± 0.04 | 1.7 | duplicate IDs + date box-plot rule | 0.51 ± 0.02 | 1.3 |
| Handwritten digits | images | real | 0.96 | 0.99 | 0.97 ± 0.01 | 0.5 | file integrity only | 0.39 ± 0.00 | 0.0 |
| Olivetti faces | images | real | 1.00 | 0.99 | 0.99 ± 0.01 | 0.0 | file integrity only | 0.39 ± 0.00 | 0.0 |
| Product photos | images | generated | 0.96 | 1.00 | 0.98 ± 0.03 | 0.6 | file integrity only | 0.32 ± 0.00 | 0.0 |

## Detection rate by error type

**Wine**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 70% | 100% |
| shifted_15_percent | 14% | 12% |
| value_from_other_row | 10% | 18% |
| wrong_units | 50% | 61% |

**Breast cancer**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 32% | 97% |
| shifted_15_percent | 28% | 34% |
| value_from_other_row | 25% | 34% |
| wrong_units | 37% | 70% |

**Diabetes**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 65% | 100% |
| shifted_15_percent | 52% | 9% |
| value_from_other_row | 5% | 7% |
| wrong_units | 85% | 80% |

**California housing**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 73% | 99% |
| shifted_15_percent | 39% | 36% |
| value_from_other_row | 9% | 19% |
| wrong_units | 63% | 70% |

**Customers**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 92% | 100% |
| shifted_15_percent | 94% | 5% |
| value_from_other_row | 7% | 4% |
| wrong_units | 100% | 62% |

**Adult census**

| Error type | AI | Baseline |
|---|---|---|
| category_case_variant | 100% | 100% |
| category_typo | 94% | 100% |
| impossible_combination | 48% | 52% |
| number_wrong_for_category | 37% | 62% |
| numeric_extra_zero | 92% | 100% |

**Customers by country**

| Error type | AI | Baseline |
|---|---|---|
| category_case_variant | 100% | 100% |
| category_typo | 89% | 100% |
| impossible_combination | 98% | 0% |
| number_wrong_for_category | 81% | 0% |
| numeric_extra_zero | 100% | 100% |

**20 Newsgroups (sci.space)**

| Error type | AI | Baseline |
|---|---|---|
| broken_encoding | 100% | 0% |
| copied_text | 94% | 94% |
| keyboard_mash | 100% | 90% |
| off_topic_text | 8% | 0% |
| truncated_text | 100% | 100% |

**Phone reviews**

| Error type | AI | Baseline |
|---|---|---|
| broken_encoding | 100% | 0% |
| copied_text | 98% | 98% |
| keyboard_mash | 100% | 100% |
| off_topic_text | 100% | 89% |
| truncated_text | 100% | 100% |

**Orders**

| Error type | AI | Baseline |
|---|---|---|
| colour_wrong_format | 100% | 0% |
| duplicate_id | 99% | 99% |
| future_date | 100% | 100% |
| id_wrong_format | 100% | 0% |
| phone_wrong_format | 100% | 1% |
| phone_wrong_length | 100% | 2% |
| placeholder_date | 100% | 100% |
| purchase_before_signup | 100% | 2% |

**Handwritten digits**

| Error type | AI | Baseline |
|---|---|---|
| blurred | 95% | 0% |
| copied_image | 96% | 0% |
| corrupted | 100% | 100% |
| darkened | 100% | 0% |
| foreign_image | 100% | 0% |
| missing_image | 100% | 100% |
| shrunk | 100% | 0% |

**Olivetti faces**

| Error type | AI | Baseline |
|---|---|---|
| blurred | 100% | 0% |
| copied_image | 92% | 0% |
| corrupted | 100% | 100% |
| darkened | 100% | 0% |
| foreign_image | 100% | 0% |
| missing_image | 100% | 100% |
| shrunk | 100% | 0% |

**Product photos**

| Error type | AI | Baseline |
|---|---|---|
| blurred | 100% | 0% |
| copied_image | 100% | 0% |
| corrupted | 100% | 100% |
| darkened | 100% | 0% |
| foreign_image | 100% | 0% |
| missing_image | 100% | 100% |
| shrunk | 100% | 0% |

