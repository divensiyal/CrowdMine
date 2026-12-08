import numpy as np
import pandas as pd

from app.services.ai_validation.base import Validator, make_finding
from app.services.ai_validation.numeric_anomaly import (
    MIN_ROWS,
    NumericAnomalyValidator,
    _to_numbers,
)
from app.services.schema_validation import is_empty


# --- Likely typos -------------------------------------------------------
# A value is a typo candidate when it is rare (at most this many rows, or
# 1% of the file) and a much more common value is spelled almost the same.
TYPO_MAX_COUNT = 2
TYPO_MAX_SHARE = 0.01
TYPO_MIN_REFERENCE_RATIO = 5
TYPO_MIN_REFERENCE_COUNT = 5
# 1 - edit distance / length of the longer value. "Femal" vs "Female" is
# 0.83, "Mlae" vs "Male" 0.75, but "Male" vs "Female" only 0.67.
TYPO_MIN_SIMILARITY = 0.75
# Values this short are too ambiguous ("M" vs "F") to call typos.
TYPO_MIN_LENGTH = 4

# --- Unusual combinations ----------------------------------------------
# A pair of values is flagged when it appears at most 10% as often as it
# would if the two columns were unrelated (lift <= 0.1), and chance alone
# would predict at least COMBINATION_MIN_EXPECTED rows. With 10 or more
# rows expected, seeing only one by chance has a probability below 0.1%.
COMBINATION_MAX_LIFT = 0.1
COMBINATION_MIN_EXPECTED = 8
# Columns with more categories than this are too sparse to pair up.
COMBINATION_MAX_CATEGORIES = 50

# --- Number unusual for its category ------------------------------------
GROUP_MIN_SIZE = 10
GROUP_Z_THRESHOLD = 3.5
# The category must explain at least this share of the number's ranking
# (between-group variance of ranks / total variance of ranks), e.g.
# city -> income. 0.5 rather than 0.3 was chosen on development runs:
# weak links such as occupation -> education level raised most of the
# false alarms.
GROUP_MIN_EXPLAINED_VARIANCE = 0.5


def _normalise(value) -> str:
    return " ".join(str(value).strip().lower().split())


def _edit_distance(a: str, b: str) -> int:
    # Optimal string alignment distance: insertions, deletions,
    # substitutions and swaps of two neighbouring letters each cost 1.
    rows = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]

    for i in range(len(a) + 1):
        rows[i][0] = i
    for j in range(len(b) + 1):
        rows[0][j] = j

    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            rows[i][j] = min(
                rows[i - 1][j] + 1,
                rows[i][j - 1] + 1,
                rows[i - 1][j - 1] + cost,
            )
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                rows[i][j] = min(rows[i][j], rows[i - 2][j - 2] + 1)

    return rows[len(a)][len(b)]


def string_similarity(a: str, b: str) -> float:
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0

    return 1 - _edit_distance(a, b) / longest


def _robust_z(values: np.ndarray, reference: np.ndarray) -> np.ndarray:
    median = np.median(reference)
    spread = 1.4826 * np.median(np.abs(reference - median))
    if spread == 0:
        spread = reference.std()
    if spread == 0:
        return np.zeros(len(values))

    return np.abs(values - median) / spread


class CategoricalAnomalyValidator(Validator):
    name = "categorical_anomaly"
    description = (
        "AI-assisted checks on categorical columns learned from the file: "
        "likely typos, unusual combinations of categories, and numbers "
        "unusual for their category"
    )
    modalities = {"categorical", "boolean"}

    def applies_to(self, profile: dict) -> tuple[bool, str]:
        columns = self.applicable_columns(profile)

        if not columns:
            return False, "No categorical or boolean columns in this file"

        if profile["row_count"] < MIN_ROWS:
            return False, (
                f"Only {profile['row_count']} rows; at least {MIN_ROWS} "
                "are needed to learn which categories are normal"
            )

        return True, f"Applies to columns: {', '.join(columns)}"

    def run(
        self,
        table: pd.DataFrame,
        profile: dict,
        context: dict,
    ) -> list[dict]:
        columns = self.applicable_columns(profile)

        # Blank values are left out; the rule checks already report them.
        values = {
            column: [
                None if is_empty(value) else str(value).strip()
                for value in table[column].tolist()
            ]
            for column in columns
        }

        findings = []
        for column in columns:
            findings.extend(self._typo_findings(column, values[column], context))

        findings.extend(self._combination_findings(columns, values, context))
        findings.extend(self._group_findings(table, profile, columns, values, context))

        return findings

    def _typo_findings(self, column: str, values: list, context: dict) -> list[dict]:
        present = [value for value in values if value is not None]
        if not present:
            return []

        raw_counts = pd.Series(present).value_counts()
        normal_counts = pd.Series([_normalise(value) for value in present]).value_counts()
        rare_limit = max(TYPO_MAX_COUNT, TYPO_MAX_SHARE * len(present))

        # For each normalised value, its most common original spelling.
        preferred = {}
        for raw, count in raw_counts.items():
            key = _normalise(raw)
            if key not in preferred or count > raw_counts[preferred[key]]:
                preferred[key] = raw

        suspects = {}

        for raw, count in raw_counts.items():
            key = _normalise(raw)

            # Same value apart from capitals or spacing ("female", "Female ").
            if raw != preferred[key] and count < raw_counts[preferred[key]]:
                suspects[raw] = (
                    preferred[key],
                    1.0,
                    f"differs from the more common '{preferred[key]}' only "
                    "in capitalisation or spacing",
                )
                continue

            if normal_counts[key] > rare_limit or len(key) < TYPO_MIN_LENGTH:
                continue

            best = None
            for other, other_count in normal_counts.items():
                if (
                    other == key
                    or other_count < TYPO_MIN_REFERENCE_COUNT
                    or other_count < TYPO_MIN_REFERENCE_RATIO * normal_counts[key]
                ):
                    continue

                similarity = string_similarity(key, other)
                if similarity >= TYPO_MIN_SIMILARITY and (best is None or similarity > best[1]):
                    best = (other, similarity)

            if best is not None:
                reference = preferred[best[0]]
                suspects[raw] = (
                    reference,
                    best[1],
                    f"looks like a misspelling of '{reference}', which appears "
                    f"{int(normal_counts[best[0]])} times",
                )

        findings = []

        for index, value in enumerate(values):
            if value not in suspects:
                continue

            reference, similarity, reason = suspects[value]
            findings.append(self._finding(
                check="category_typo",
                row=index + 1,
                field=column,
                message=f"{column}='{value}' {reason} (similarity {similarity:.2f})",
                score=round(similarity, 3),
                score_type="string_similarity",
                action=f"Check whether '{value}' should be '{reference}'",
                context=context,
                suggestion=reference,
            ))

        return findings

    def _combination_findings(self, columns: list[str], values: dict, context: dict) -> list[dict]:
        findings = []

        for first_index, first in enumerate(columns):
            for second in columns[first_index + 1:]:
                pairs = [
                    (a, b) for a, b in zip(values[first], values[second])
                    if a is not None and b is not None
                ]
                if not pairs:
                    continue

                first_counts = pd.Series([_normalise(a) for a, _ in pairs]).value_counts()
                second_counts = pd.Series([_normalise(b) for _, b in pairs]).value_counts()

                if (
                    len(first_counts) > COMBINATION_MAX_CATEGORIES
                    or len(second_counts) > COMBINATION_MAX_CATEGORIES
                ):
                    continue

                pair_counts = pd.Series(
                    [(_normalise(a), _normalise(b)) for a, b in pairs]
                ).value_counts()
                total = len(pairs)

                for index, (a, b) in enumerate(zip(values[first], values[second])):
                    if a is None or b is None:
                        continue

                    key_a, key_b = _normalise(a), _normalise(b)
                    observed = int(pair_counts[(key_a, key_b)])
                    expected = first_counts[key_a] * second_counts[key_b] / total

                    lift = observed / expected

                    if lift > COMBINATION_MAX_LIFT or expected < COMBINATION_MIN_EXPECTED:
                        continue

                    findings.append(self._finding(
                        check="category_combination",
                        row=index + 1,
                        field=f"{first} + {second}",
                        message=(
                            f"{first}='{a}' with {second}='{b}' appears {observed} "
                            f"time(s), but about {expected:.0f} would be expected "
                            f"if the two were unrelated (lift {lift:.2f})"
                        ),
                        score=round(lift, 3),
                        score_type="lift",
                        action="Check whether these two values belong together",
                        context=context,
                    ))

        return findings

    def _group_findings(
        self,
        table: pd.DataFrame,
        profile: dict,
        columns: list[str],
        values: dict,
        context: dict,
    ) -> list[dict]:
        numeric_columns = NumericAnomalyValidator().applicable_columns(profile)
        findings = []

        for numeric_column in numeric_columns:
            numbers = _to_numbers(table[numeric_column].tolist())
            known = ~np.isnan(numbers)
            if known.sum() < MIN_ROWS:
                continue

            # Every value unusual for its own category is flagged, including
            # values that are also unusual for the whole file: leaving those
            # to the numeric validator let many slip past both validators.
            # The overall deviation is kept only to word the message.
            overall = np.full(len(numbers), np.inf)
            overall[known] = _robust_z(numbers[known], numbers[known])

            for column in columns:
                groups = pd.Series([
                    _normalise(value) if value is not None else None
                    for value in values[column]
                ])

                # Only compare within groups when the category actually
                # explains the number (like the 0.5 correlation rule for
                # related numeric columns). Measured on ranks, so a few
                # extreme values (an income with an extra zero) cannot hide
                # a strong link such as city -> income.
                known_numbers = pd.Series(numbers)[known & groups.notna().to_numpy()].rank()
                known_groups = groups[known & groups.notna().to_numpy()]
                if known_numbers.var() == 0 or len(known_numbers) < MIN_ROWS:
                    continue
                explained = (
                    known_numbers.groupby(known_groups).transform("mean").var()
                    / known_numbers.var()
                )
                if explained < GROUP_MIN_EXPLAINED_VARIANCE:
                    continue

                for group, group_rows in groups.groupby(groups).groups.items():
                    rows = np.array([row for row in group_rows if known[row]])
                    if len(rows) < GROUP_MIN_SIZE:
                        continue

                    within = _robust_z(numbers[rows], numbers[rows])

                    for row, deviation in zip(rows, within):
                        if deviation <= GROUP_Z_THRESHOLD:
                            continue

                        group_median = float(np.median(numbers[rows]))
                        findings.append(self._finding(
                            check="category_group_deviation",
                            row=int(row) + 1,
                            field=f"{numeric_column} by {column}",
                            message=(
                                f"{numeric_column}={numbers[row]:.6g} is unusual for "
                                f"{column}='{values[column][row]}' (typical for that "
                                f"group {group_median:.6g}; {deviation:.1f} typical "
                                "spreads away)"
                                + (
                                    ", though normal for the file overall"
                                    if overall[row] <= GROUP_Z_THRESHOLD
                                    else ""
                                )
                            ),
                            score=round(float(deviation), 2),
                            score_type="group_deviation",
                            action=f"Check {numeric_column} for this {column}",
                            context=context,
                        ))

        return findings

    def _finding(self, check, row, field, message, score, score_type, action, context, suggestion=None):
        if row in context.get("invalid_rows", set()):
            message += ". This row also failed the schema rule checks"

        return make_finding(
            check=check,
            status="review",
            message=message,
            method=self.name,
            row=row,
            field=field,
            score=score,
            score_type=score_type,
            recommended_action=action,
            suggestion=suggestion,
        )
