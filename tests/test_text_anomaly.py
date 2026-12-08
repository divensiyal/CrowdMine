import numpy as np
import pandas as pd

from app.services.ai_validation.framework import run_validation_on_table
from app.services.ai_validation.text_anomaly import character_likelihoods


OPENERS = [
    "I bought this phone last month", "Got this as a gift for my birthday",
    "Upgraded from my old phone", "Been using it for two weeks",
    "Ordered it during the sale", "My brother recommended this model",
    "Switched to this phone recently", "Purchased it online",
]
ASPECTS = [
    ["the battery easily lasts a full day", "battery drains quickly when gaming",
     "charging is really fast", "the battery life could be better"],
    ["the camera takes sharp photos in daylight", "night photos are a bit grainy",
     "the front camera is great for video calls", "portrait mode works well"],
    ["the screen is bright and colourful", "the display is smooth for scrolling",
     "the screen scratches too easily", "outdoor visibility is good"],
    ["performance is fast for daily apps", "it heats up during long games",
     "apps open quickly", "it lags sometimes with many tabs"],
    ["the speakers are loud and clear", "call quality is excellent",
     "the build feels premium", "it is a little heavy in the hand"],
]
CLOSERS = [
    "Overall good value for money.", "Would recommend it to friends.",
    "Not perfect but happy with it.", "Delivery was quick too.",
    "Four stars from me.", "Expected a bit more for the price.",
]


def _reviews(count=300, seed=3):
    # Every review uses a different combination of sentence parts, so the
    # clean data has no duplicates of its own.
    rng = np.random.default_rng(seed)
    used = set()
    rows = []

    while len(rows) < count:
        opener = str(rng.choice(OPENERS))
        aspects = [str(rng.choice(ASPECTS[a])) for a in rng.choice(len(ASPECTS), 2, replace=False)]
        closer = str(rng.choice(CLOSERS))

        key = (opener, frozenset(aspects), closer)
        if key in used:
            continue
        used.add(key)

        rows.append({
            "review_id": f"R{len(rows) + 1:04d}",
            "review": f"{opener} and {aspects[0]}, while {aspects[1]}. {closer}",
        })

    return rows


def _findings(rows):
    report = run_validation_on_table(pd.DataFrame(rows, dtype=str), [])
    return [finding for finding in report["findings"] if finding["method"] == "text_anomaly"]


def _checks_by_row(findings):
    checks = {}
    for finding in findings:
        checks.setdefault(finding["row"], set()).add(finding["check"])
    return checks


def test_junk_text_scores_lower_than_real_text():
    texts = [row["review"] for row in _reviews(50)] + ["asdkjh qwzx lkjhgf poiuyt zxcvbn"]

    scores = character_likelihoods(texts)

    assert scores[-1] < scores[:-1].min()


def test_clean_reviews_have_no_findings():
    assert _findings(_reviews()) == []


def test_planted_text_problems_are_flagged():
    rows = _reviews()
    rows[10]["review"] = "asdkjh qwzx lkjhgf poiuyt zxcvbn mnbvcx qwerty"
    rows[20]["review"] = (
        "Preheat the oven, mix two cups of flour with sugar and eggs, "
        "then bake the cake for forty minutes."
    )
    rows[30]["review"] = rows[5]["review"].replace("phone", "mobile")
    rows[40]["review"] = "The screen is bright and the camera itâ€™s great, battery lasts all day."
    rows[50]["review"] = "यह फोन बहुत अच्छा है और कैमरा शानदार है, बैटरी पूरे दिन चलती है"
    rows[60]["review"] = "ok"

    checks = _checks_by_row(_findings(rows))

    assert set(checks) == {11, 21, 31, 41, 51, 61}
    assert "text_junk" in checks[11]
    assert "text_off_topic" in checks[21]
    assert checks[31] == {"text_near_duplicate"}
    assert "broken_encoding" in checks[41]
    assert "text_junk" in checks[51]
    assert "text_length" in checks[61]


def test_near_duplicate_names_the_original_row():
    rows = _reviews()
    rows[30]["review"] = rows[5]["review"]

    findings = [f for f in _findings(rows) if f["check"] == "text_near_duplicate"]

    assert len(findings) == 1
    assert "row 6" in findings[0]["message"]
    assert findings[0]["score_type"] == "text_similarity"


def test_small_file_falls_back_with_reason():
    report = run_validation_on_table(pd.DataFrame(_reviews(10), dtype=str), [])
    reasons = {item["validator"]: item["reason"] for item in report["strategies"]["not_applied"]}

    assert reasons["text_anomaly"].startswith("Only 10 rows")
