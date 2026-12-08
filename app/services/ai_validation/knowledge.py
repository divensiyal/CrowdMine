import re
from datetime import date, datetime

import pandas as pd

from app.services.ai_validation.base import Validator, make_finding
from app.services.ai_validation.numeric_anomaly import MIN_ROWS
from app.services.ai_validation.text_prior import load_model, non_latin_share, pair_score
from app.services.schema_validation import TYPE_ALIASES, is_empty, parse_value


# Built-in knowledge for when there is no earlier data to learn from:
# it works on a single record. Every finding is a "review".

# Common-sense limits for fields recognised by a word in their name.
RANGES = [
    ({"age"}, 0, 120, "an age"),
    ({"percent", "percentage", "pct"}, 0, 100, "a percentage"),
    ({"rating", "stars"}, 0, 10, "a rating"),
    ({"latitude", "lat"}, -90, 90, "a latitude"),
    ({"longitude", "lon", "lng"}, -180, 180, "a longitude"),
    ({"year"}, 1800, date.today().year + 1, "a year"),
]

# Amounts that cannot be negative.
NON_NEGATIVE = {
    "income", "salary", "price", "cost", "spend", "spending", "amount",
    "quantity", "count", "weight", "height", "distance", "area",
    "population", "revenue", "sales", "visits", "fee", "wage",
}

EMAIL_WORDS = {"email", "mail"}
URL_WORDS = {"url", "link", "website", "homepage", "site"}
PHONE_WORDS = {"phone", "mobile", "telephone", "tel", "cell"}
BIRTH_WORDS = {"birth", "dob", "birthday", "born"}

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
URL = re.compile(r"^(https?://)?(www\.)?[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+(/\S*)?$")
PHONE_CHARACTERS = re.compile(r"^[0-9+()\-.\s]+$")

TEXT_MODALITIES = {"text", "categorical", "identifier"}
EARLIEST_DATE = datetime(1900, 1, 1)


def name_words(name: str) -> set[str]:
    # "customer_Age" -> {"customer", "age"}
    return set(re.split(r"[^a-z0-9]+", str(name).lower())) - {""}


def _to_datetime(value):
    parsed, error = parse_value(value, "datetime")
    if error:
        parsed, error = parse_value(value, "date")
    if error:
        return None
    if isinstance(parsed, date) and not isinstance(parsed, datetime):
        parsed = datetime(parsed.year, parsed.month, parsed.day)
    return parsed.replace(tzinfo=None)


class KnowledgeValidator(Validator):
    name = "knowledge_priors"
    description = (
        "Built-in knowledge that needs no earlier data: a pre-trained English "
        "character model for text, and common-sense ranges and formats for "
        "well-known fields such as age, email, phone and dates"
    )

    def _checks_for(self, column: dict, schema: dict) -> list[str]:
        words = name_words(column["column"])
        declared = TYPE_ALIASES.get(str(schema.get("data_type", "")).strip().lower())
        has_limits = schema.get("min_value") is not None or schema.get("max_value") is not None
        checks = []

        if column["modality"] in TEXT_MODALITIES and declared not in ("integer", "number", "date", "datetime"):
            checks.append("text")
        if column["modality"] == "numeric" and not has_limits:
            if any(words & names for names, *_ in RANGES):
                checks.append("range")
            if words & NON_NEGATIVE:
                checks.append("non_negative")
        if words & EMAIL_WORDS:
            checks.append("email")
        if words & URL_WORDS or str(schema.get("data_type", "")).lower() == "url":
            checks.append("url")
        # An email or link field is never checked as a phone number.
        if words & PHONE_WORDS and "email" not in checks and "url" not in checks:
            checks.append("phone")
        if column["modality"] == "datetime":
            checks.append("date")

        # Emails, links and phone numbers have their own format checks;
        # they are not sentences, so the English model does not apply.
        if {"email", "url", "phone"} & set(checks) and "text" in checks:
            checks.remove("text")

        return checks

    def _schema_by_column(self, profile: dict, context: dict | None) -> dict:
        fields = {f["field_name"].strip().lower(): f for f in (context or {}).get("schema_fields", [])}
        return {
            column["column"]: fields.get(str(column["column"]).strip().lower(), {})
            for column in profile["columns"]
        }

    def applicable_columns(self, profile: dict) -> list[str]:
        # Without the schema here, a column counts when it could get any
        # of the checks; run() decides precisely.
        return [
            column["column"]
            for column in profile["columns"]
            if self._checks_for(column, {})
        ]

    def applies_to(self, profile: dict) -> tuple[bool, str]:
        columns = self.applicable_columns(profile)
        if not columns:
            return False, "No columns that the built-in knowledge covers"
        return True, f"Applies to columns: {', '.join(columns)} (needs no earlier data)"

    def run(self, table: pd.DataFrame, profile: dict, context: dict) -> list[dict]:
        schema_by_column = self._schema_by_column(profile, context)
        model = load_model()
        findings = []

        for column in profile["columns"]:
            name = column["column"]
            checks = self._checks_for(column, schema_by_column[name])
            values = table[name].tolist()
            filled = sum(not is_empty(value) for value in values)

            for index, value in enumerate(values):
                if is_empty(value):
                    continue

                text = str(value).strip()
                row = index + 1
                found = None

                # With 20+ values the learned text checks take over.
                if "text" in checks and model and filled < MIN_ROWS and len(text) >= model["min_length"]:
                    if non_latin_share(text) > 0.5:
                        found = ("text_other_script",
                                 f"{name}='{_preview(text)}' is written in a different script from "
                                 "the English text expected here",
                                 "Check whether this text should be in English", None)
                    elif sum(c.isalpha() for c in text) >= 6:
                        score = pair_score(text, model)
                        if score < model["threshold"]:
                            found = ("text_unlikely_english",
                                     f"{name}='{_preview(text)}' does not read like normal English "
                                     f"(language-model score {score:.2f}, typical English above "
                                     f"{model['threshold']:.2f}); it may be junk or keyboard mashing",
                                     "Check whether this text is meaningful", round(score, 3))

                number, number_error = parse_value(value, "number")
                if "range" in checks and number_error is None:
                    for names, low, high, label in RANGES:
                        if name_words(name) & names and not low <= number <= high:
                            found = found or ("implausible_value",
                                     f"{name}={text} is not a realistic value for {label} "
                                     f"(expected {low} to {high})",
                                     "Check this value", None)
                            break
                if "non_negative" in checks and number_error is None and number < 0:
                    found = found or ("implausible_value",
                             f"{name}={text} is negative, which is unusual for this kind of amount",
                             "Check whether the sign is correct", None)

                if "email" in checks and not EMAIL.match(text):
                    found = found or ("invalid_email", f"{name}='{text}' is not a valid email address",
                             "Enter an address like name@example.com", None)
                if "url" in checks and not URL.match(text):
                    found = found or ("invalid_url", f"{name}='{text}' is not a valid web address",
                             "Enter a link like https://example.com", None)
                if "phone" in checks:
                    digits = sum(c.isdigit() for c in text)
                    if not PHONE_CHARACTERS.match(text) or not 7 <= digits <= 15:
                        found = found or ("invalid_phone",
                                 f"{name}='{text}' does not look like a phone number "
                                 f"({digits} digits; phone numbers have 7 to 15)",
                                 "Check the number of digits", None)

                if "date" in checks:
                    moment = _to_datetime(value)
                    if moment is not None and moment < EARLIEST_DATE:
                        found = found or ("implausible_date",
                                 f"{name}='{text}' is before 1900, which is often a placeholder",
                                 "Check whether this date is real", None)
                    elif moment is not None and name_words(name) & BIRTH_WORDS and moment > datetime.now():
                        found = found or ("implausible_date", f"{name}='{text}' is a birth date in the future",
                                 "Check the year", None)

                if found:
                    check, message, action, score = found
                    if row in context.get("invalid_rows", set()):
                        message += ". This row also failed the schema rule checks"
                    findings.append(make_finding(
                        check=check, status="review", message=message, method=self.name,
                        row=row, field=name, score=score,
                        score_type="language_model_score" if score is not None else None,
                        recommended_action=action,
                    ))

        return findings


def _preview(text: str, length: int = 60) -> str:
    return text if len(text) <= length else text[:length] + "..."
