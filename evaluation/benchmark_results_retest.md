# CrowdMine AI validation benchmark (fresh held-out runs)

Each dataset: a random sample with errors planted in 10% of rows (evenly across its error types), averaged over 20 runs (seeds 200-219). No schema rules are used, so this measures the AI validators alone. A row counts as flagged by the AI when any AI validator gives it a `review` or `fail`.

## Overall

| Dataset | Data type | Source | AI precision | AI recall | AI F1 | AI false alarms per 100 clean rows | Baseline | Baseline F1 | Baseline false alarms per 100 |
|---|---|---|---|---|---|---|---|---|---|
| Wine | numeric | real | 0.59 | 0.44 | 0.50 ± 0.10 | 3.4 | box-plot rule per column | 0.46 ± 0.06 | 9.2 |
| Breast cancer | numeric | real | 0.20 | 0.27 | 0.23 ± 0.05 | 12.1 | box-plot rule per column | 0.27 ± 0.02 | 29.9 |
| Diabetes | numeric | real | 0.84 | 0.52 | 0.64 ± 0.04 | 1.1 | box-plot rule per column | 0.47 ± 0.02 | 7.1 |
| California housing | numeric | real | 0.72 | 0.45 | 0.55 ± 0.06 | 1.9 | box-plot rule per column | 0.35 ± 0.02 | 18.2 |
| Customers | numeric | generated | 0.98 | 0.75 | 0.84 ± 0.04 | 0.2 | box-plot rule per column | 0.51 ± 0.05 | 4.4 |
| Adult census | categorical + numeric | real | 0.77 | 0.72 | 0.74 ± 0.03 | 2.5 | rare values + box-plot rule | 0.28 ± 0.01 | 45.2 |
| Customers by country | categorical + numeric | generated | 0.78 | 0.93 | 0.85 ± 0.03 | 2.9 | rare values + box-plot rule | 0.75 ± 0.00 | 0.0 |
| 20 Newsgroups (sci.space) | text | real | 0.74 | 0.80 | 0.77 ± 0.03 | 3.2 | length outliers + exact duplicates | 0.70 ± 0.03 | 0.4 |
| Phone reviews | text | generated | 1.00 | 0.99 | 0.99 ± 0.01 | 0.1 | length outliers + exact duplicates | 0.85 ± 0.02 | 0.6 |
| Orders | IDs, codes, dates | generated | 0.90 | 1.00 | 0.95 ± 0.04 | 1.3 | duplicate IDs + date box-plot rule | 0.51 ± 0.01 | 1.3 |
| Handwritten digits | images | real | 0.96 | 0.99 | 0.97 ± 0.02 | 0.5 | file integrity only | 0.39 ± 0.00 | 0.0 |
| Olivetti faces | images | real | 1.00 | 0.99 | 0.99 ± 0.01 | 0.0 | file integrity only | 0.39 ± 0.00 | 0.0 |
| Product photos | images | generated | 0.96 | 1.00 | 0.98 ± 0.02 | 0.5 | file integrity only | 0.32 ± 0.00 | 0.0 |

## Detection rate by error type

**Wine**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 73% | 99% |
| shifted_15_percent | 19% | 15% |
| value_from_other_row | 5% | 11% |
| wrong_units | 65% | 75% |

**Breast cancer**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 31% | 99% |
| shifted_15_percent | 25% | 30% |
| value_from_other_row | 24% | 31% |
| wrong_units | 29% | 68% |

**Diabetes**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 66% | 100% |
| shifted_15_percent | 51% | 13% |
| value_from_other_row | 8% | 8% |
| wrong_units | 82% | 81% |

**California housing**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 69% | 99% |
| shifted_15_percent | 44% | 38% |
| value_from_other_row | 7% | 20% |
| wrong_units | 61% | 70% |

**Customers**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 92% | 100% |
| shifted_15_percent | 94% | 8% |
| value_from_other_row | 11% | 5% |
| wrong_units | 98% | 68% |

**Adult census**

| Error type | AI | Baseline |
|---|---|---|
| category_case_variant | 100% | 100% |
| category_typo | 94% | 100% |
| impossible_combination | 43% | 50% |
| number_wrong_for_category | 32% | 63% |
| numeric_extra_zero | 89% | 100% |

**Customers by country**

| Error type | AI | Baseline |
|---|---|---|
| category_case_variant | 100% | 100% |
| category_typo | 87% | 100% |
| impossible_combination | 99% | 0% |
| number_wrong_for_category | 77% | 0% |
| numeric_extra_zero | 100% | 100% |

**20 Newsgroups (sci.space)**

| Error type | AI | Baseline |
|---|---|---|
| broken_encoding | 100% | 0% |
| copied_text | 95% | 93% |
| keyboard_mash | 100% | 89% |
| off_topic_text | 5% | 0% |
| truncated_text | 100% | 100% |

**Phone reviews**

| Error type | AI | Baseline |
|---|---|---|
| broken_encoding | 100% | 1% |
| copied_text | 96% | 93% |
| keyboard_mash | 100% | 100% |
| off_topic_text | 100% | 97% |
| truncated_text | 100% | 100% |

**Orders**

| Error type | AI | Baseline |
|---|---|---|
| colour_wrong_format | 100% | 1% |
| duplicate_id | 100% | 100% |
| future_date | 100% | 100% |
| id_wrong_format | 100% | 0% |
| phone_wrong_format | 100% | 0% |
| phone_wrong_length | 100% | 2% |
| placeholder_date | 100% | 100% |
| purchase_before_signup | 100% | 0% |

**Handwritten digits**

| Error type | AI | Baseline |
|---|---|---|
| blurred | 97% | 0% |
| copied_image | 97% | 0% |
| corrupted | 100% | 100% |
| darkened | 100% | 0% |
| foreign_image | 100% | 0% |
| missing_image | 100% | 100% |
| shrunk | 100% | 0% |

**Olivetti faces**

| Error type | AI | Baseline |
|---|---|---|
| blurred | 100% | 0% |
| copied_image | 91% | 0% |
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

