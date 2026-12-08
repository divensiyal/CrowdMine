import json
import re
from functools import lru_cache
from pathlib import Path


# A character-pair model of English, trained once on real writing by
# evaluation/train_text_prior.py. It lets a single text value be judged
# without any earlier data from the request.
MODEL_PATH = Path(__file__).parent / "priors" / "english_characters.json"


def characters(text: str) -> list[str]:
    # Same simplification as the per-file text model: lower case, digits
    # treated alike, with start and end markers.
    simplified = ["0" if c.isdigit() else c for c in str(text).lower()]
    return ["^"] + simplified + ["$"]


def pair_score(text: str, model: dict) -> float:
    # Average log-probability of the text's character pairs: close to the
    # model's usual values for English, much lower for junk.
    vocabulary = set(model["vocabulary"])
    chars = [c if c in vocabulary else "?" for c in characters(text)]
    pairs = list(zip(chars, chars[1:]))

    total = 0.0
    for first, second in pairs:
        total += model["pairs"].get(first + second, model["unseen"].get(first, -12.0))

    return total / max(len(pairs), 1)


@lru_cache(maxsize=1)
def load_model() -> dict | None:
    if not MODEL_PATH.is_file():
        return None
    return json.loads(MODEL_PATH.read_text(encoding="utf-8"))


NON_LATIN_LETTER = re.compile(r"[^\W\d_a-zA-ZÀ-ɏ]")


def non_latin_share(text: str) -> float:
    letters = [c for c in str(text) if c.isalpha()]
    if not letters:
        return 0.0
    return sum(bool(NON_LATIN_LETTER.match(c)) for c in letters) / len(letters)
