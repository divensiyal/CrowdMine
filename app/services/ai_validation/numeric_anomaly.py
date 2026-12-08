import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import HuberRegressor

from app.services.ai_validation.base import Validator, make_finding
from app.services.schema_validation import parse_value


# Below this many rows the model cannot learn what "normal" looks like.
MIN_ROWS = 20

# Columns missing more than half their values are left out of the model.
MAX_MISSING_RATE = 0.5

N_ESTIMATORS = 200

# Fixed so the same file always gives the same result.
RANDOM_STATE = 42

# A row is flagged when its anomaly score is a far-out outlier among this
# file's scores (above Q3 + 3 * IQR) and also above 0.5, the point where
# the original Isolation Forest paper starts to treat scores as
# anomalous. The stricter 3 * IQR fence (rather than 1.5) was chosen on
# the phase 5 development runs: it cut false alarms on clustered real
# data (census, orders) without lowering average F1.
IQR_MULTIPLIER = 3.0
MIN_ANOMALY_SCORE = 0.5

# Two numeric columns are treated as related when their Spearman (rank)
# correlation is at least this strong, in either direction. Each related
# pair adds one "relationship" feature to the model.
MIN_RELATIONSHIP_CORRELATION = 0.5
MAX_RELATIONSHIPS = 10

# Isolation Forest picks one feature at random per split, so a row that
# is extreme in only one relationship can be diluted among the other
# features. Rows further than this many typical spreads from a learned
# relationship are therefore also flagged directly. 4 (rather than 3)
# was chosen on the phase 5 development runs: real measurements have
# heavier tails, and 3 raised many false alarms on wine and tumour data.
RELATIONSHIP_Z_THRESHOLD = 4.0

# How many features to name when explaining why a row was flagged, and
# how far from typical (in robust z-score units) a feature must be to be
# named. The single most unusual feature is always named.
MAX_EXPLAINED_FEATURES = 2
MIN_EXPLAINED_DEVIATION = 2.0


def _to_numbers(values: list) -> np.ndarray:
    numbers = []

    for value in values:
        parsed, error = parse_value(value, "number")
        numbers.append(np.nan if error else parsed)

    return np.array(numbers, dtype=float)


def _robust_spread(values: np.ndarray) -> np.ndarray:
    # Typical spread of each column, based on the median absolute
    # deviation so a few extreme values do not inflate it. Falls back to
    # the standard deviation, then to 1, for nearly constant columns.
    median = np.median(values, axis=0)
    spread = 1.4826 * np.median(np.abs(values - median), axis=0)
    spread = np.where(spread > 0, spread, values.std(axis=0))

    return np.where(spread > 0, spread, 1.0)


def _deviations(matrix: np.ndarray) -> np.ndarray:
    # How far each value is from its column's median, measured in
    # "typical spreads" (a robust z-score). Used only to explain flags,
    # not to decide them.
    return np.abs(matrix - np.median(matrix, axis=0)) / _robust_spread(matrix)


def _related_pairs(matrix: np.ndarray) -> list[tuple[int, int]]:
    correlations = pd.DataFrame(matrix).corr(method="spearman").to_numpy()

    pairs = [
        (abs(correlations[x, y]), x, y)
        for x in range(matrix.shape[1])
        for y in range(x + 1, matrix.shape[1])
        if not np.isnan(correlations[x, y])
        and abs(correlations[x, y]) >= MIN_RELATIONSHIP_CORRELATION
    ]

    pairs.sort(reverse=True)

    return [(x, y) for _, x, y in pairs[:MAX_RELATIONSHIPS]]


def _fit_pairs(space: np.ndarray, pairs: list[tuple[int, int]]) -> list[tuple[np.ndarray, np.ndarray]]:
    # For each pair on this scale: how many typical spreads each row's y
    # is from the fitted line, and the y the line expects.
    spread = _robust_spread(space)
    centre = np.median(space, axis=0)
    scaled = (space - centre) / spread
    fitted = []

    for x, y in pairs:
        model = HuberRegressor(max_iter=500)
        model.fit(scaled[:, [x]], scaled[:, y])

        expected = model.predict(scaled[:, [x]]) * spread[y] + centre[y]
        residual = space[:, y] - expected
        fitted.append((residual / _robust_spread(residual[:, None])[0], expected))

    return fitted


def _relationship_features(matrix: np.ndarray) -> tuple[np.ndarray, list[dict]]:
    # For each related pair (x, y), learn "y is usually about a + b * x"
    # and measure how far each row's actual y is from that expectation.
    # Huber regression is used because, unlike ordinary least squares, a
    # few bad rows cannot drag the fitted line far away from the rest.
    #
    # Columns that are always positive (money, weights, distances) are also
    # compared on a log scale, where the relationship is about proportions:
    # "spend is about 30% of income" holds for a high earner too. A row
    # only breaks the relationship if it is far off on both scales, so
    # neither a high earner nor a modest spender is flagged just for where
    # they sit in the range.
    positive = (matrix > 0).all(axis=0)
    log_space = np.where(positive, np.log(np.where(matrix > 0, matrix, 1)), matrix)

    pairs = _related_pairs(matrix)
    features = []
    relationships = []

    if not pairs:
        return np.empty((matrix.shape[0], 0)), []

    fits = [_fit_pairs(matrix, pairs)]
    if positive.any():
        fits.append(_fit_pairs(log_space, pairs))

    for index, (x, y) in enumerate(pairs):
        scores = np.column_stack([fit[index][0] for fit in fits])
        expecteds = np.column_stack([fit[index][1] for fit in fits])
        if positive[y] and len(fits) > 1:
            expecteds[:, 1] = np.exp(expecteds[:, 1])
        else:
            scores, expecteds = scores[:, :1], expecteds[:, :1]

        # Keep, for each row, the scale on which it looks most normal.
        best = np.argmin(np.abs(scores), axis=1)
        rows = np.arange(len(best))
        features.append(scores[rows, best])
        relationships.append({"x": x, "y": y, "expected": expecteds[rows, best]})

    if not features:
        return np.empty((matrix.shape[0], 0)), []

    return np.column_stack(features), relationships


def _format_number(value: float) -> str:
    return f"{value:.6g}"


class NumericAnomalyValidator(Validator):
    name = "numeric_anomaly"
    description = (
        "AI-assisted anomaly detection on numeric columns: Isolation "
        "Forest for unusual records, plus learned relationships between "
        "related columns (Huber regression)"
    )
    modalities = {"numeric"}

    def applicable_columns(self, profile: dict) -> list[str]:
        return [
            column["column"]
            for column in profile["columns"]
            if column["modality"] == "numeric"
            and column["numeric_summary"]
            and column["numeric_summary"]["std"] > 0
            and column["missing_rate"] <= MAX_MISSING_RATE
        ]

    def applies_to(self, profile: dict) -> tuple[bool, str]:
        columns = self.applicable_columns(profile)

        if not columns:
            return False, "No numeric columns with varying values"

        if profile["row_count"] < MIN_ROWS:
            return False, (
                f"Only {profile['row_count']} rows; at least {MIN_ROWS} "
                "are needed for anomaly detection"
            )

        return True, f"Applies to columns: {', '.join(columns)}"

    def run(
        self,
        table: pd.DataFrame,
        profile: dict,
        context: dict,
    ) -> list[dict]:
        columns = self.applicable_columns(profile)

        matrix = np.column_stack([
            _to_numbers(table[column].tolist())
            for column in columns
        ])

        # Blank or unreadable values are filled with the column median
        # for the model only; the rule checks have already reported them.
        missing = np.isnan(matrix)
        medians = np.nanmedian(matrix, axis=0)
        matrix = np.where(missing, medians, matrix)

        relationship_matrix, relationships = _relationship_features(matrix)
        features = np.hstack([matrix, relationship_matrix])

        model = IsolationForest(
            n_estimators=N_ESTIMATORS,
            random_state=RANDOM_STATE,
        )
        model.fit(features)

        # scikit-learn returns the negative of the paper's score. Flip it
        # so higher means more unusual, roughly in the range 0 to 1.
        scores = -model.score_samples(features)

        q1, q3 = np.percentile(scores, [25, 75])
        threshold = max(q3 + IQR_MULTIPLIER * (q3 - q1), MIN_ANOMALY_SCORE)

        # One deviation per feature: the raw columns first, then one per
        # relationship (already scaled, so only the size matters).
        deviations = np.hstack([
            _deviations(matrix),
            np.abs(relationship_matrix),
        ])

        ranking = np.argsort(-scores)
        flagged = [index for index in ranking if scores[index] > threshold]

        findings = []

        for rank, index in enumerate(flagged, start=1):
            row_number = int(index) + 1

            ordered = np.argsort(-deviations[index])[:MAX_EXPLAINED_FEATURES]
            top_features = [ordered[0]] + [
                feature for feature in ordered[1:]
                if deviations[index, feature] >= MIN_EXPLAINED_DEVIATION
            ]

            reasons = []
            fields = []

            for feature in top_features:
                if feature < len(columns):
                    reasons.append(
                        f"{columns[feature]}={_format_number(matrix[index, feature])} "
                        f"(typical {_format_number(medians[feature])})"
                        + (" [was missing]" if missing[index, feature] else "")
                    )
                    fields.append(columns[feature])
                else:
                    relationship = relationships[feature - len(columns)]
                    x, y = relationship["x"], relationship["y"]
                    reasons.append(
                        f"{columns[y]}={_format_number(matrix[index, y])} is "
                        f"unusual for {columns[x]}={_format_number(matrix[index, x])} "
                        f"(expected about "
                        f"{_format_number(relationship['expected'][index])})"
                        + (
                            " [a value was missing]"
                            if missing[index, x] or missing[index, y]
                            else ""
                        )
                    )
                    fields.append(f"{columns[y]} vs {columns[x]}")

            message = (
                f"Unusual combination of numeric values, ranked {rank} of "
                f"{len(table)} rows (anomaly score {scores[index]:.3f}, "
                f"flag threshold {threshold:.3f}). Most unusual: "
                + "; ".join(reasons)
            )

            if row_number in context.get("invalid_rows", set()):
                message += ". This row also failed the schema rule checks"

            findings.append(make_finding(
                check="numeric_anomaly",
                status="review",
                message=message,
                method="isolation_forest",
                row=row_number,
                field=", ".join(fields),
                score=round(float(scores[index]), 4),
                score_type="anomaly_score",
                recommended_action=(
                    "Have a person check this record. An unusual value "
                    "is not necessarily wrong"
                ),
            ))

        findings.extend(
            self._relationship_findings(
                matrix, missing, columns, relationship_matrix, relationships, context
            )
        )

        return findings

    def _relationship_findings(
        self,
        matrix: np.ndarray,
        missing: np.ndarray,
        columns: list[str],
        relationship_matrix: np.ndarray,
        relationships: list[dict],
        context: dict,
    ) -> list[dict]:
        findings = []

        for index in range(matrix.shape[0]):
            row_number = index + 1

            for feature, relationship in enumerate(relationships):
                deviation = abs(relationship_matrix[index, feature])
                x, y = relationship["x"], relationship["y"]

                # A median-filled value is not real data, so a broken
                # relationship involving it would be a misleading finding.
                if deviation <= RELATIONSHIP_Z_THRESHOLD or missing[index, x] or missing[index, y]:
                    continue

                message = (
                    f"{columns[y]}={_format_number(matrix[index, y])} does not "
                    f"fit the usual relationship with {columns[x]}="
                    f"{_format_number(matrix[index, x])} (expected about "
                    f"{_format_number(relationship['expected'][index])}; "
                    f"{deviation:.1f} typical spreads away, threshold "
                    f"{RELATIONSHIP_Z_THRESHOLD:g})"
                )

                if row_number in context.get("invalid_rows", set()):
                    message += ". This row also failed the schema rule checks"

                findings.append(make_finding(
                    check="relationship_anomaly",
                    status="review",
                    message=message,
                    method="relationship_model",
                    row=row_number,
                    field=f"{columns[y]} vs {columns[x]}",
                    score=round(float(deviation), 2),
                    score_type="relationship_deviation",
                    recommended_action=(
                        "Have a person check these two values. The "
                        "relationship was learned from this file and may "
                        "not hold for every record"
                    ),
                ))

        return findings
