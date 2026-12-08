# CrowdMine AI validation benchmark (development runs)

Each dataset: a random sample with errors planted in 10% of rows (evenly across its error types), averaged over 5 runs (seeds 0-4). No schema rules are used, so this measures the AI validators alone. A row counts as flagged by the AI when any AI validator gives it a `review` or `fail`.

## Overall

| Dataset | Data type | Source | AI precision | AI recall | AI F1 | AI false alarms per 100 clean rows | Baseline | Baseline F1 | Baseline false alarms per 100 |
|---|---|---|---|---|---|---|---|---|---|
| Wine | numeric | real | 0.55 | 0.38 | 0.44 ± 0.11 | 3.4 | box-plot rule per column | 0.48 ± 0.07 | 8.4 |
| Breast cancer | numeric | real | 0.18 | 0.25 | 0.21 ± 0.04 | 12.9 | box-plot rule per column | 0.27 ± 0.03 | 30.2 |
| Diabetes | numeric | real | 0.82 | 0.45 | 0.58 ± 0.04 | 1.1 | box-plot rule per column | 0.47 ± 0.02 | 6.6 |
| California housing | numeric | real | 0.73 | 0.47 | 0.57 ± 0.04 | 2.0 | box-plot rule per column | 0.34 ± 0.02 | 18.2 |
| Customers | numeric | generated | 0.98 | 0.74 | 0.84 ± 0.02 | 0.2 | box-plot rule per column | 0.51 ± 0.05 | 4.4 |
| Adult census | categorical + numeric | real | 0.71 | 0.65 | 0.68 ± 0.04 | 3.0 | rare values + box-plot rule | 0.28 ± 0.01 | 46.3 |
| Customers by country | categorical + numeric | generated | 0.73 | 0.76 | 0.75 ± 0.02 | 3.1 | rare values + box-plot rule | 0.75 ± 0.00 | 0.0 |
| 20 Newsgroups (sci.space) | text | real | 0.74 | 0.80 | 0.77 ± 0.01 | 3.1 | length outliers + exact duplicates | 0.71 ± 0.01 | 0.4 |
| Phone reviews | text | generated | 0.99 | 0.98 | 0.98 ± 0.01 | 0.2 | length outliers + exact duplicates | 0.86 ± 0.01 | 0.4 |
| Orders | IDs, codes, dates | generated | 0.88 | 1.00 | 0.93 ± 0.09 | 2.0 | duplicate IDs + date box-plot rule | 0.51 ± 0.01 | 1.3 |
| Handwritten digits | images | real | 0.94 | 0.99 | 0.96 ± 0.02 | 0.8 | file integrity only | 0.39 ± 0.00 | 0.0 |
| Olivetti faces | images | real | 1.00 | 0.99 | 0.99 ± 0.01 | 0.0 | file integrity only | 0.39 ± 0.00 | 0.0 |
| Product photos | images | generated | 0.96 | 0.99 | 0.97 ± 0.03 | 0.6 | file integrity only | 0.32 ± 0.00 | 0.0 |

## Detection rate by error type

**Wine**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 68% | 100% |
| shifted_15_percent | 20% | 20% |
| value_from_other_row | 5% | 15% |
| wrong_units | 48% | 68% |

**Breast cancer**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 28% | 99% |
| shifted_15_percent | 16% | 30% |
| value_from_other_row | 21% | 33% |
| wrong_units | 33% | 70% |

**Diabetes**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 58% | 100% |
| shifted_15_percent | 36% | 9% |
| value_from_other_row | 4% | 11% |
| wrong_units | 80% | 76% |

**California housing**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 75% | 99% |
| shifted_15_percent | 44% | 36% |
| value_from_other_row | 6% | 22% |
| wrong_units | 65% | 62% |

**Customers**

| Error type | AI | Baseline |
|---|---|---|
| extra_zero | 91% | 100% |
| shifted_15_percent | 93% | 12% |
| value_from_other_row | 7% | 7% |
| wrong_units | 100% | 66% |

**Adult census**

| Error type | AI | Baseline |
|---|---|---|
| category_case_variant | 99% | 100% |
| category_typo | 92% | 100% |
| impossible_combination | 40% | 56% |
| number_wrong_for_category | 19% | 71% |
| numeric_extra_zero | 73% | 100% |

**Customers by country**

| Error type | AI | Baseline |
|---|---|---|
| category_case_variant | 100% | 100% |
| category_typo | 85% | 100% |
| impossible_combination | 95% | 0% |
| number_wrong_for_category | 0% | 0% |
| numeric_extra_zero | 100% | 100% |

**20 Newsgroups (sci.space)**

| Error type | AI | Baseline |
|---|---|---|
| broken_encoding | 100% | 0% |
| copied_text | 95% | 92% |
| keyboard_mash | 100% | 95% |
| off_topic_text | 5% | 0% |
| truncated_text | 100% | 100% |

**Phone reviews**

| Error type | AI | Baseline |
|---|---|---|
| broken_encoding | 100% | 0% |
| copied_text | 92% | 92% |
| keyboard_mash | 100% | 100% |
| off_topic_text | 100% | 98% |
| truncated_text | 100% | 100% |

**Orders**

| Error type | AI | Baseline |
|---|---|---|
| colour_wrong_format | 100% | 0% |
| duplicate_id | 100% | 100% |
| future_date | 100% | 100% |
| id_wrong_format | 100% | 0% |
| phone_wrong_format | 100% | 4% |
| phone_wrong_length | 100% | 0% |
| placeholder_date | 100% | 100% |
| purchase_before_signup | 100% | 0% |

**Handwritten digits**

| Error type | AI | Baseline |
|---|---|---|
| blurred | 100% | 0% |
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
| copied_image | 90% | 0% |
| corrupted | 100% | 100% |
| darkened | 100% | 0% |
| foreign_image | 100% | 0% |
| missing_image | 100% | 100% |
| shrunk | 100% | 0% |

