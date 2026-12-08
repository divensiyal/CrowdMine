from itertools import groupby

import pandas as pd

from app.services.ai_validation.base import Validator, make_finding
from app.services.ai_validation.knowledge import NON_NEGATIVE, name_words
from app.services.ai_validation.numeric_anomaly import MIN_ROWS
from app.services.schema_validation import is_empty, parse_value


# A column has a learned format when at least this share of its values
# share one shape; values whose shape covers at most FORMAT_MAX_SHARE of
# the column (or 2 rows in small files) are flagged.
FORMAT_MIN_DOMINANT_SHARE = 0.9
FORMAT_MAX_SHARE = 0.02
FORMAT_MAX_COUNT = 2

# A column is expected to be unique when at least this share of its
# values are distinct.
UNIQUE_MIN_SHARE = 0.95

# Free text has no single format, so it is left to the text validator.
# Category values legitimately differ in shape ("Private" vs
# "Self-emp-not-inc"); the categorical validator checks them for typos.
SKIPPED_MODALITIES = {"text", "empty", "categorical", "boolean"}

# Number columns get the exact (length-aware) check only when nearly all
# values have the same length, as in phone numbers or PIN codes. Otherwise
# 100 would be flagged merely for having more digits than 99.
CODE_MIN_DOMINANT_SHARE = 0.99
# ...and only when the value is outside the usual-length values' range,
# widened by a full range on each side (an 8-digit number among 10-digit
# phone numbers is far outside; 104511 among 5-digit incomes is not).
RANGE_MARGIN = 1.0
# Amounts (income, price, spend, ...) never get the length check: there a
# longer number is simply a bigger amount, which the numeric validators
# already judge. Codes such as phone numbers and PIN codes keep it.


def _character_class(character: str) -> str:
    if character.isdigit():
        return "9"
    if character.isalpha():
        return "A" if character.isupper() else "a"
    if character.isspace():
        return " "
    return character


def value_mask(value: str) -> str:
    # "AB-1234" -> "AA-9999"
    return "".join(_character_class(character) for character in value)


def coarse_shape(value: str) -> str:
    # Runs of the same class collapse: "AB-1234" -> "A-9"
    return "".join(key for key, _ in groupby(value_mask(value)))


def general_shape(value: str) -> str:
    # Letters and digits are treated alike, so codes that mix them at
    # random still share a shape: "#A1B2C3" -> "#X", "red" -> "X"
    classes = ["X" if character.isalnum() else _character_class(character) for character in value]
    return "".join(key for key, _ in groupby(classes))


WHOLE_NUMBER = "whole number"
DECIMAL_NUMBER = "decimal number"


def as_number_or(shape_of):
    # In number columns valid numbers are only told apart as whole or
    # decimal; other differences ("1,000", "12 kg") keep their shape.
    def shape(value: str) -> str:
        number, error = parse_value(value, "number")
        if error is not None:
            return shape_of(value)
        return WHOLE_NUMBER if float(number).is_integer() and "." not in value else DECIMAL_NUMBER
    return shape


class FormatAnomalyValidator(Validator):
    name = "format_anomaly"
    description = (
        "AI-assisted format checks for any column type: learns each "
        "column's usual value format and expected uniqueness from the file"
    )

    def applicable_columns(self, profile: dict) -> list[str]:
        return [
            column["column"]
            for column in profile["columns"]
            if column["modality"] not in SKIPPED_MODALITIES
        ]

    def applies_to(self, profile: dict) -> tuple[bool, str]:
        columns = self.applicable_columns(profile)

        if not columns:
            return False, "No columns with a learnable format"

        if profile["row_count"] < MIN_ROWS:
            return False, (
                f"Only {profile['row_count']} rows; at least {MIN_ROWS} "
                "are needed to learn a column's usual format"
            )

        return True, f"Applies to columns: {', '.join(columns)}"

    def run(
        self,
        table: pd.DataFrame,
        profile: dict,
        context: dict,
    ) -> list[dict]:
        modalities = {
            column["column"]: column["modality"]
            for column in profile["columns"]
        }

        findings = []

        for column in self.applicable_columns(profile):
            values = [
                None if is_empty(value) else str(value).strip()
                for value in table[column].tolist()
            ]

            # Broad to detailed; the first level that flags a value wins.
            numeric = modalities[column] == "numeric"
            amount = bool(name_words(column) & NON_NEGATIVE)
            general = as_number_or(general_shape) if numeric else general_shape
            coarse = as_number_or(coarse_shape) if numeric else coarse_shape
            for shape_of, min_share, range_check in (
                (general, FORMAT_MIN_DOMINANT_SHARE, False),
                (coarse, FORMAT_MIN_DOMINANT_SHARE, False),
                (value_mask, CODE_MIN_DOMINANT_SHARE if numeric else FORMAT_MIN_DOMINANT_SHARE, numeric),
            ):
                if numeric and amount and shape_of is value_mask:
                    continue
                findings.extend(self._shape_findings(
                    column, values, shape_of, min_share, range_check, context
                ))

            if modalities[column] == "identifier":
                findings.extend(self._duplicate_findings(column, values, context))

        # A value can break several levels at once; one finding per row
        # and column is enough.
        unique = {}
        for finding in findings:
            unique.setdefault((finding["row"], finding["field"], finding["check"]), finding)

        return list(unique.values())

    def _shape_findings(self, column, values, shape_of, min_share, range_check, context) -> list[dict]:
        present = [(index, value) for index, value in enumerate(values) if value is not None]
        if len(present) < MIN_ROWS:
            return []

        shapes = pd.Series([shape_of(value) for _, value in present])
        counts = shapes.value_counts()
        dominant, dominant_count = counts.index[0], int(counts.iloc[0])

        if dominant_count / len(present) < min_share:
            return []

        rare_limit = max(FORMAT_MAX_COUNT, FORMAT_MAX_SHARE * len(present))
        example = next(value for (_, value), shape in zip(present, shapes) if shape == dominant)

        if range_check:
            # In a number column, a different length only matters when the
            # value is also outside the range of the usual-length values:
            # 104511 next to 5-digit incomes is a normal measurement, an
            # 8-digit number among 10-digit phone numbers is not.
            usual = [
                parse_value(value, "number")[0]
                for (_, value), shape in zip(present, shapes)
                if shape == dominant and parse_value(value, "number")[1] is None
            ]
            low, high = min(usual), max(usual)
            margin = RANGE_MARGIN * (high - low)

        findings = []

        for (index, value), shape in zip(present, shapes):
            if shape == dominant or counts[shape] > rare_limit:
                continue

            # A decimal in a whole-number column is a real signal (16.5
            # among whole amounts may be in the wrong units); a whole
            # number in a decimal column is just how it was written.
            if dominant == DECIMAL_NUMBER and shape == WHOLE_NUMBER:
                continue

            if range_check:
                number, error = parse_value(value, "number")
                if error is None and low - margin <= number <= high + margin:
                    continue

            share = counts[shape] / len(present)
            findings.append(_finding(
                check="format",
                row=index + 1,
                field=column,
                message=(
                    f"{column}='{value}' has format '{value_mask(value)}', but "
                    f"{dominant_count / len(present):.0%} of values look like "
                    f"'{example}' (format '{value_mask(example)}'). "
                    "A = capital letter, a = small letter, 9 = digit"
                ),
                score=round(float(share), 4),
                score_type="format_share",
                action=f"Check whether '{value}' is in the expected format",
                context=context,
            ))

        return findings

    def _duplicate_findings(self, column, values, context) -> list[dict]:
        present = [value for value in values if value is not None]
        if not present:
            return []

        counts = pd.Series(present).value_counts()
        if len(counts) / len(present) < UNIQUE_MIN_SHARE:
            return []

        findings = []
        first_row = {}

        # The first occurrence is kept; each later one is flagged and names
        # the row it repeats.
        for index, value in enumerate(values):
            if value is None:
                continue
            if value not in first_row:
                first_row[value] = index + 1
                continue

            findings.append(_finding(
                check="duplicate_identifier",
                row=index + 1,
                field=column,
                message=(
                    f"{column}='{value}' was already used in row {first_row[value]}, "
                    f"in a column where {len(counts) / len(present):.0%} of values "
                    "are unique"
                ),
                score=None,
                score_type=None,
                action="Check whether this record is a duplicate or has the wrong ID",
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
        method=FormatAnomalyValidator.name,
        row=row,
        field=field,
        score=score,
        score_type=score_type,
        recommended_action=action,
    )
