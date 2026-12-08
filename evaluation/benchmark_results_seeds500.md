# CrowdMine AI validation benchmark (fresh held-out runs, seeds 500-519)

Each dataset: a random sample with errors planted in 10% of rows (evenly across its error types), averaged over 20 runs (seeds 500-519). No schema rules are used, so this measures the AI validators alone. A row counts as flagged by the AI when any AI validator gives it a `review` or `fail`.

## Overall

| Dataset | Data type | Source | AI precision | AI recall | AI F1 | AI false alarms per 100 clean rows | Baseline | Baseline F1 | Baseline false alarms per 100 |
|---|---|---|---|---|---|---|---|---|---|
| Wine | numeric | real | 0.98 | 0.32 | 0.48 ± 0.10 | 0.1 | box-plot rule per column | 0.45 ± 0.06 | 9.1 |
| Breast cancer | numeric | real | 0.29 | 0.21 | 0.24 ± 0.06 | 5.7 | box-plot rule per column | 0.26 ± 0.02 | 30.0 |
| Diabetes | numeric | real | 0.89 | 0.51 | 0.64 ± 0.05 | 0.7 | box-plot rule per column | 0.48 ± 0.03 | 6.6 |
| California housing | numeric | real | 0.76 | 0.45 | 0.56 ± 0.05 | 1.6 | box-plot rule per column | 0.35 ± 0.02 | 17.8 |
| Customers | numeric | generated | 0.98 | 0.72 | 0.83 ± 0.04 | 0.2 | box-plot rule per column | 0.52 ± 0.05 | 3.8 |
| Adult census | categorical + numeric | real | 0.75 | 0.72 | 0.74 ± 0.03 | 2.7 | rare values + box-plot rule | 0.28 ± 0.01 | 45.2 |
| Customers by country | categorical + numeric | generated | 0.80 | 0.92 | 0.86 ± 0.04 | 2.5 | rare values + box-plot rule | 0.75 ± 0.00 | 0.0 |
| 20 Newsgroups (sci.space) | text | real | 0.76 | 0.81 | 0.78 ± 0.04 | 3.0 | length outliers + exact duplicates | 0.70 ± 0.03 | 0.5 |
| Phone reviews | text | generated | 0.99 | 0.99 | 0.99 ± 0.01 | 0.1 | length outliers + exact duplicates | 0.84 ± 0.02 | 0.7 |
| Orders | IDs, codes, dates | generated | 0.91 | 1.00 | 0.95 ± 0.05 | 1.2 | duplicate IDs + date box-plot rule | 0.51 ± 0.01 | 1.2 |
| Handwritten digits | images | real | 0.96 | 0.98 | 0.97 ± 0.02 | 0.5 | file integrity only | 0.39 ± 0.00 | 0.0 |
| Olivetti faces | images | real | 1.00 | 0.98 | 0.99 ± 0.01 | 0.0 | file integrity only | 0.39 ± 0.00 | 0.0 |
| Product photos | images | generated | 0.97 | 1.00 | 0.98 ± 0.03 | 0.4 | file integrity only | 0.32 ± 0.00 | 0.0 |

## Detection rate by error type

**Wine**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 59% | 100% |
| shifted_15_percent | 9% | 15% |
| value_from_other_row | 2% | 11% |
| wrong_units | 48% | 70% |

**Breast cancer**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 24% | 99% |
| shifted_15_percent | 16% | 29% |
| value_from_other_row | 19% | 31% |
| wrong_units | 25% | 63% |

**Diabetes**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 70% | 100% |
| shifted_15_percent | 50% | 14% |
| value_from_other_row | 3% | 10% |
| wrong_units | 80% | 80% |

**California housing**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 73% | 99% |
| shifted_15_percent | 41% | 30% |
| value_from_other_row | 8% | 19% |
| wrong_units | 58% | 69% |

**Customers**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 92% | 100% |
| shifted_15_percent | 89% | 6% |
| value_from_other_row | 7% | 5% |
| wrong_units | 97% | 71% |

**Adult census**

| Error type | AI | Baseline |
|---|---|---|
| category_case_variant | 100% | 100% |
| category_typo | 97% | 100% |
| impossible_combination | 46% | 49% |
| number_wrong_for_category | 28% | 64% |
| numeric_extra_zero | 92% | 100% |

**Customers by country**

| Error type | AI | Baseline |
|---|---|---|
| category_case_variant | 100% | 100% |
| category_typo | 85% | 100% |
| impossible_combination | 98% | 0% |
| number_wrong_for_category | 78% | 0% |
| numeric_extra_zero | 100% | 100% |

**20 Newsgroups (sci.space)**

| Error type | AI | Baseline |
|---|---|---|
| broken_encoding | 100% | 0% |
| copied_text | 95% | 95% |
| keyboard_mash | 100% | 89% |
| off_topic_text | 9% | 0% |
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
| colour_wrong_format | 100% | 1% |
| duplicate_id | 100% | 100% |
| future_date | 100% | 100% |
| id_wrong_format | 100% | 1% |
| phone_wrong_format | 100% | 2% |
| phone_wrong_length | 100% | 0% |
| placeholder_date | 100% | 100% |
| purchase_before_signup | 100% | 3% |

**Handwritten digits**

| Error type | AI | Baseline |
|---|---|---|
| blurred | 98% | 0% |
| copied_image | 92% | 0% |
| corrupted | 100% | 100% |
| darkened | 100% | 0% |
| foreign_image | 100% | 0% |
| missing_image | 100% | 100% |
| shrunk | 100% | 0% |

**Olivetti faces**

| Error type | AI | Baseline |
|---|---|---|
| blurred | 100% | 0% |
| copied_image | 89% | 0% |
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

