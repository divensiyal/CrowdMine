import pandas as pd


# Statuses used across every validator:
#   pass    - check ran and found nothing wrong
#   fail    - a definite rule violation
#   warning - something worth knowing that is not necessarily wrong
#   review  - flagged by a statistical/AI method; a human should look
STATUSES = ("pass", "fail", "warning", "review")

DEFAULT_ACTIONS = {
    "pass": "No action needed",
    "fail": "Correct or reject this value",
    "warning": "Check whether this is expected",
    "review": "Have a person review this record before accepting it",
}


def make_finding(
    check: str,
    status: str,
    message: str,
    method: str,
    row: int | None = None,
    field: str | None = None,
    score: float | None = None,
    score_type: str | None = None,
    recommended_action: str | None = None,
    suggestion: str | None = None,
) -> dict:
    if status not in STATUSES:
        raise ValueError(f"Unknown status '{status}'")

    # score_type says what the number means (for example
    # "anomaly_score"), so different kinds of score are never mixed up.
    return {
        "row": row,
        "field": field,
        "check": check,
        "status": status,
        "message": message,
        "method": method,
        "score": score,
        "score_type": score_type if score is not None else None,
        "recommended_action": recommended_action or DEFAULT_ACTIONS[status],
        # A likely correct value, when there is an obvious one (a typo's
        # common spelling), so an interface can offer a one-click fix.
        "suggestion": suggestion,
    }


class Validator:
    # Every specialised validator (numeric anomaly detection, text,
    # image, geospatial, ...) is a subclass of this.

    name = "base"
    description = ""

    # Column modalities this validator knows how to handle.
    modalities: set[str] = set()

    def applicable_columns(self, profile: dict) -> list[str]:
        return [
            column["column"]
            for column in profile["columns"]
            if column["modality"] in self.modalities
        ]

    def applies_to(self, profile: dict) -> tuple[bool, str]:
        columns = self.applicable_columns(profile)

        if not columns:
            wanted = ", ".join(sorted(self.modalities))
            return False, f"No {wanted} columns in this file"

        return True, f"Applies to columns: {', '.join(columns)}"

    def run(
        self,
        table: pd.DataFrame,
        profile: dict,
        context: dict,
    ) -> list[dict]:
        raise NotImplementedError
