from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from app.services.ai_validation.base import Validator, make_finding
from app.services.ai_validation.numeric_anomaly import MIN_ROWS
from app.services.schema_validation import is_empty, parse_value


# A date this many typical spreads from the column's median is flagged
# (for example a 1900-01-01 placeholder among recent dates).
DATE_Z_THRESHOLD = 3.5

# Future dates are only suspicious in a column that is otherwise in the
# past (dates of birth, purchase dates), not in one of due dates.
PAST_MIN_SHARE = 0.95

# An order between two date columns (start <= end) is learned when at
# least this share of rows follow it.
ORDER_MIN_SUPPORT = 0.95

# Seconds are counted from this fixed date. Python's own .timestamp()
# fails on Windows for dates before 1970, such as 1900 placeholders.
EPOCH = datetime(1970, 1, 1)


def _to_timestamp(value) -> float | None:
    if is_empty(value):
        return None

    parsed, error = parse_value(value, "datetime")
    if error:
        parsed, error = parse_value(value, "date")
    if error:
        return None

    if isinstance(parsed, date) and not isinstance(parsed, datetime):
        parsed = datetime(parsed.year, parsed.month, parsed.day)

    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)

    return (parsed - EPOCH).total_seconds()


def _robust_z(values: np.ndarray) -> np.ndarray:
    median = np.median(values)
    spread = 1.4826 * np.median(np.abs(values - median))
    if spread == 0:
        spread = values.std()
    if spread == 0:
        return np.zeros(len(values))

    return np.abs(values - median) / spread


class DatetimeAnomalyValidator(Validator):
    name = "datetime_anomaly"
    description = (
        "AI-assisted checks on date columns learned from the file: dates "
        "far outside the usual range, unexpected future dates, and broken "
        "order between date columns"
    )
    modalities = {"datetime"}

    def applies_to(self, profile: dict) -> tuple[bool, str]:
        columns = self.applicable_columns(profile)

        if not columns:
            return False, "No date columns in this file"

        if profile["row_count"] < MIN_ROWS:
            return False, (
                f"Only {profile['row_count']} rows; at least {MIN_ROWS} "
                "are needed to learn what normal dates look like"
            )

        return True, f"Applies to columns: {', '.join(columns)}"

    def run(
        self,
        table: pd.DataFrame,
        profile: dict,
        context: dict,
    ) -> list[dict]:
        columns = self.applicable_columns(profile)
        now = (datetime.now() - EPOCH).total_seconds()

        stamps = {
            column: np.array([
                np.nan if (stamp := _to_timestamp(value)) is None else stamp
                for value in table[column].tolist()
            ])
            for column in columns
        }

        findings = []

        for column in columns:
            values = stamps[column]
            known = ~np.isnan(values)
            if known.sum() < MIN_ROWS:
                continue

            deviations = np.full(len(values), 0.0)
            deviations[known] = _robust_z(values[known])
            median = (EPOCH + timedelta(seconds=float(np.median(values[known])))).date()

            for row in np.where(deviations > DATE_Z_THRESHOLD)[0]:
                findings.append(_finding(
                    check="date_outlier",
                    row=int(row) + 1,
                    field=column,
                    message=(
                        f"{column}='{table[column].iloc[row]}' is far from the "
                        f"column's usual dates (median {median}; "
                        f"{deviations[row]:.1f} typical spreads away)"
                    ),
                    score=round(float(deviations[row]), 2),
                    score_type="date_deviation",
                    action="Check whether this date is correct or a placeholder",
                    context=context,
                ))

            past_share = float((values[known] <= now).mean())
            if past_share >= PAST_MIN_SHARE:
                for row in np.where(known & (values > now))[0]:
                    findings.append(_finding(
                        check="future_date",
                        row=int(row) + 1,
                        field=column,
                        message=(
                            f"{column}='{table[column].iloc[row]}' is in the future, "
                            f"but {past_share:.0%} of this column's dates are in the past"
                        ),
                        score=round(past_share, 4),
                        score_type="learned_rule_support",
                        action="Check whether this date was entered correctly",
                        context=context,
                    ))

        findings.extend(self._order_findings(table, columns, stamps, context))

        return findings

    def _order_findings(self, table, columns, stamps, context) -> list[dict]:
        findings = []

        for first_index, first in enumerate(columns):
            for second in columns[first_index + 1:]:
                both = ~np.isnan(stamps[first]) & ~np.isnan(stamps[second])
                if both.sum() < MIN_ROWS:
                    continue

                a, b = stamps[first], stamps[second]
                for earlier, later, x, y in ((first, second, a, b), (second, first, b, a)):
                    support = float((x[both] <= y[both]).mean())
                    if support < ORDER_MIN_SUPPORT:
                        continue

                    for row in np.where(both & (x > y))[0]:
                        findings.append(_finding(
                            check="date_order",
                            row=int(row) + 1,
                            field=f"{earlier} <= {later}",
                            message=(
                                f"{earlier}='{table[earlier].iloc[row]}' is after "
                                f"{later}='{table[later].iloc[row]}', but in "
                                f"{support:.0%} of rows {earlier} comes first"
                            ),
                            score=round(support, 4),
                            score_type="learned_rule_support",
                            action=f"Check whether {earlier} and {later} are correct",
                            context=context,
                        ))

        return findings


def _finding(check, row, field, message, score, score_type, action, context):
    if row in context.get("invalid_rows", set()):
        message += ". This row also failed the schema rule checks"

    return make_finding(
        check=check,
        status="review",
        message=message,
        method=DatetimeAnomalyValidator.name,
        row=row,
        field=field,
        score=score,
        score_type=score_type,
        recommended_action=action,
    )
