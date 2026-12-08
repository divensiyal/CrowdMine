# CrowdMine AI validation benchmark (held-out runs)

Each dataset: a random sample with errors planted in 10% of rows (evenly across its error types), averaged over 20 runs (seeds 100-119). No schema rules are used, so this measures the AI validators alone. A row counts as flagged by the AI when any AI validator gives it a `review` or `fail`.

## Overall

| Dataset | Data type | Source | AI precision | AI recall | AI F1 | AI false alarms per 100 clean rows | Baseline | Baseline F1 | Baseline false alarms per 100 |
|---|---|---|---|---|---|---|---|---|---|
| Wine | numeric | real | 0.60 | 0.40 | 0.47 ± 0.12 | 3.0 | box-plot rule per column | 0.42 ± 0.06 | 9.3 |
| Breast cancer | numeric | real | 0.18 | 0.25 | 0.21 ± 0.03 | 12.3 | box-plot rule per column | 0.25 ± 0.02 | 30.2 |
| Diabetes | numeric | real | 0.83 | 0.50 | 0.62 ± 0.06 | 1.1 | box-plot rule per column | 0.47 ± 0.05 | 7.0 |
| California housing | numeric | real | 0.71 | 0.44 | 0.54 ± 0.05 | 2.0 | box-plot rule per column | 0.35 ± 0.02 | 18.6 |
| Customers | numeric | generated | 0.98 | 0.74 | 0.85 ± 0.02 | 0.1 | box-plot rule per column | 0.51 ± 0.05 | 4.6 |
| Adult census | categorical + numeric | real | 0.75 | 0.66 | 0.70 ± 0.03 | 2.4 | rare values + box-plot rule | 0.29 ± 0.02 | 43.7 |
| Customers by country | categorical + numeric | generated | 0.76 | 0.78 | 0.77 ± 0.04 | 2.8 | rare values + box-plot rule | 0.75 ± 0.00 | 0.0 |
| 20 Newsgroups (sci.space) | text | real | 0.76 | 0.81 | 0.78 ± 0.04 | 2.9 | length outliers + exact duplicates | 0.70 ± 0.03 | 0.6 |
| Phone reviews | text | generated | 0.99 | 0.99 | 0.99 ± 0.01 | 0.1 | length outliers + exact duplicates | 0.85 ± 0.02 | 0.7 |
| Orders | IDs, codes, dates | generated | 0.91 | 1.00 | 0.95 ± 0.03 | 1.2 | duplicate IDs + date box-plot rule | 0.51 ± 0.01 | 1.3 |
| Handwritten digits | images | real | 0.97 | 0.99 | 0.98 ± 0.02 | 0.4 | file integrity only | 0.39 ± 0.00 | 0.0 |
| Olivetti faces | images | real | 1.00 | 0.99 | 0.99 ± 0.01 | 0.0 | file integrity only | 0.39 ± 0.00 | 0.0 |
| Product photos | images | generated | 0.98 | 0.99 | 0.99 ± 0.02 | 0.3 | file integrity only | 0.32 ± 0.00 | 0.0 |

## Detection rate by error type

**Wine**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 68% | 99% |
| shifted_15_percent | 14% | 6% |
| value_from_other_row | 9% | 12% |
| wrong_units | 58% | 60% |

**Breast cancer**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 30% | 97% |
| shifted_15_percent | 20% | 24% |
| value_from_other_row | 19% | 30% |
| wrong_units | 29% | 62% |

**Diabetes**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 68% | 100% |
| shifted_15_percent | 44% | 16% |
| value_from_other_row | 8% | 9% |
| wrong_units | 79% | 75% |

**California housing**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 64% | 99% |
| shifted_15_percent | 42% | 38% |
| value_from_other_row | 8% | 20% |
| wrong_units | 60% | 71% |

**Customers**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 91% | 100% |
| shifted_15_percent | 94% | 13% |
| value_from_other_row | 8% | 5% |
| wrong_units | 100% | 70% |

**Adult census**

| Error type | AI | Baseline |
|---|---|---|
| category_case_variant | 99% | 100% |
| category_typo | 95% | 100% |
| impossible_combination | 47% | 49% |
| number_wrong_for_category | 13% | 66% |
| numeric_extra_zero | 74% | 100% |

**Customers by country**

| Error type | AI | Baseline |
|---|---|---|
| category_case_variant | 100% | 100% |
| category_typo | 86% | 100% |
| impossible_combination | 96% | 0% |
| number_wrong_for_category | 9% | 0% |
| numeric_extra_zero | 100% | 100% |

**20 Newsgroups (sci.space)**

| Error type | AI | Baseline |
|---|---|---|
| broken_encoding | 100% | 0% |
| copied_text | 97% | 96% |
| keyboard_mash | 100% | 87% |
| off_topic_text | 8% | 0% |
| truncated_text | 100% | 100% |

**Phone reviews**

| Error type | AI | Baseline |
|---|---|---|
| broken_encoding | 100% | 0% |
| copied_text | 96% | 96% |
| keyboard_mash | 100% | 100% |
| off_topic_text | 100% | 92% |
| truncated_text | 100% | 100% |

**Orders**

| Error type | AI | Baseline |
|---|---|---|
| colour_wrong_format | 100% | 1% |
| duplicate_id | 100% | 100% |
| future_date | 100% | 100% |
| id_wrong_format | 100% | 0% |
| phone_wrong_format | 100% | 0% |
| phone_wrong_length | 100% | 0% |
| placeholder_date | 100% | 100% |
| purchase_before_signup | 100% | 2% |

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
| blurred | 99% | 0% |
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
| copied_image | 95% | 0% |
| corrupted | 100% | 100% |
| darkened | 100% | 0% |
| foreign_image | 100% | 0% |
| missing_image | 100% | 100% |
| shrunk | 100% | 0% |

