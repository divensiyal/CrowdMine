"""
Trains CrowdMine's built-in English character model, used to judge a
single text value when a request has no earlier data to learn from.

Run from the backend folder (needs the 20 Newsgroups data, downloaded
once by scikit-learn):
    python -m evaluation.train_text_prior

It learns how often each pair of characters follows another in real
English writing, then calibrates a "this is not normal English"
threshold on separate texts it never saw, and saves both to
app/services/ai_validation/priors/english_characters.json.

Training text:
- the 20 Newsgroups training posts (mostly American English), and
- Indian English: the opening sections of English Wikipedia articles
  about Indian places, people, food, festivals and culture, so Indian
  names and words are not mistaken for gibberish. Downloaded once and
  cached in evaluation/text_corpus/ (not committed). Every fifth article
  is held out: never trained on, used only to set the threshold and to
  report results.
"""

import hashlib
import json
import math
import random
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path

import httpx
import numpy as np
from sklearn.datasets import fetch_20newsgroups

from app.services.ai_validation.text_prior import characters, pair_score


OUTPUT = Path("app/services/ai_validation/priors/english_characters.json")

# Characters seen fewer times than this are treated as "rare".
MIN_CHARACTER_COUNT = 50

# Share of real English texts allowed to fall below the threshold.
FALSE_ALARM_RATE = 0.005

MIN_LENGTH = 12

CORPUS_CACHE = Path(__file__).resolve().parent / "text_corpus" / "indian_wikipedia.json"
# Wikimedia asks automated clients to say who they are and how to reach them.
USER_AGENT = "CrowdMineStudentProject/1.0 (https://github.com/divensiyal/CrowdMine; final-year project, text model training)"
ARTICLES_PER_CATEGORY = 200
# English Wikipedia categories of Indian topics.
INDIAN_CATEGORIES = [
    "Cities and towns in Karnataka", "Cities and towns in Tamil Nadu", "Cities and towns in Kerala",
    "Cities and towns in Andhra Pradesh", "Cities and towns in Telangana", "Cities and towns in Maharashtra",
    "Cities and towns in Uttar Pradesh", "Cities and towns in West Bengal", "Cities and towns in Odisha",
    "Cities and towns in Punjab, India", "Cities and towns in Gujarat", "Cities and towns in Rajasthan",
    "Neighbourhoods in Bangalore", "Districts of Karnataka", "Rivers of India",
    "Indian cuisine", "Karnataka cuisine", "South Indian cuisine", "Indian desserts", "Indian breads",
    "Hindu festivals", "Festivals in India", "Indian clothing",
    "Indian cricketers", "Male actors in Kannada cinema", "Actresses in Kannada cinema",
    "Male actors in Tamil cinema", "Indian women scientists", "Kannada-language writers",
    "Indian classical musicians", "Engineering colleges in Karnataka", "Companies based in Bengaluru",
    # People, for names.
    "Kannada people", "Tamil people", "Telugu people", "Malayali people", "Bengali people",
    "Marathi people", "Indian film actresses", "Indian male film actors", "Indian women writers",
    "Indian engineers", "Indian businesspeople", "Indian badminton players", "Indian footballers",
    "Members of the Karnataka Legislative Assembly", "Indian Hindus",
    # Villages, for place names.
    "Villages in Mysore district", "Villages in Mandya district", "Villages in Tumkur district",
    "Villages in Dharwad district", "Villages in Udupi district",
]
HELD_OUT_EVERY = 5
# Indian sentences count this many times in training, so the much larger
# newsgroup collection does not drown them out.
INDIAN_WEIGHT = 3


def sentences(posts):
    # Short pieces of real text, similar in length to typed form values.
    pieces = []
    for post in posts:
        for line in post.replace("\n", " ").split(". "):
            line = " ".join(line.split())
            if MIN_LENGTH <= len(line) <= 300 and sum(c.isalpha() for c in line) > 0.6 * len(line):
                pieces.append(line)
    return pieces


@lru_cache(maxsize=1)
def _client() -> httpx.Client:
    # One client reuses its connection: a new secure connection can take
    # seconds to set up, a reused one costs nothing.
    return httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=60)


def _wiki(params: dict) -> dict:
    for attempt in range(4):
        try:
            response = _client().get("https://en.wikipedia.org/w/api.php", params={"format": "json", **params})
            response.raise_for_status()
            return response.json()
        except Exception:
            if attempt == 3:
                raise
            time.sleep(3 * (attempt + 1))


def indian_english() -> dict[str, str]:
    # {article title: opening section text}, downloaded once and cached;
    # categories added later are fetched on the next run.
    done_file = CORPUS_CACHE.with_name("categories_done.json")
    articles = json.loads(CORPUS_CACHE.read_text(encoding="utf-8")) if CORPUS_CACHE.is_file() else {}
    done = set(json.loads(done_file.read_text(encoding="utf-8"))) if done_file.is_file() else set()
    if articles and not done_file.is_file():
        # Made before categories were tracked: the first list was fetched.
        done = set(INDIAN_CATEGORIES[:32])
    missing = [category for category in INDIAN_CATEGORIES if category not in done]
    if not missing:
        return articles

    def members(category: str) -> list[dict]:
        return _wiki({
            "action": "query", "list": "categorymembers", "cmtitle": category,
            "cmnamespace": "0|14", "cmlimit": 500,
        }).get("query", {}).get("categorymembers", [])

    for category in missing:
        # Articles in the category, then in its sub-categories (one level:
        # "Cities and towns in Karnataka" is mostly one sub-category per
        # district).
        found = members(f"Category:{category}")
        titles = [member["title"] for member in found if member["ns"] == 0]
        for sub in [member["title"] for member in found if member["ns"] == 14]:
            if len(titles) >= ARTICLES_PER_CATEGORY:
                break
            titles += [member["title"] for member in members(sub) if member["ns"] == 0]
        titles = [title for title in dict.fromkeys(titles) if title not in articles][:ARTICLES_PER_CATEGORY]

        for start in range(0, len(titles), 20):
            pages = _wiki({
                "action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1,
                "exlimit": 20, "titles": "|".join(titles[start:start + 20]),
            }).get("query", {}).get("pages", {})
            for page in pages.values():
                text = page.get("extract") or ""
                if len(text) > 200:
                    articles[page["title"]] = text
        done.add(category)
        print(f"  {category}: {len(articles)} articles so far", flush=True)

        CORPUS_CACHE.parent.mkdir(exist_ok=True)
        CORPUS_CACHE.write_text(json.dumps(articles), encoding="utf-8")
        done_file.write_text(json.dumps(sorted(done)), encoding="utf-8")

    return articles


def title_text(title: str) -> str:
    # "Hubballi (city)" -> "Hubballi": titles are short values like the
    # names and places people type.
    return title.split(" (")[0].strip()


def short_pieces(texts, rng, count):
    # Pieces of 2-4 words, like typed form values (names, places, items).
    pieces = []
    for text in texts:
        words = text.split()
        if len(words) < 2:
            continue
        size = rng.randint(2, 4)
        start = rng.randint(0, max(0, len(words) - size))
        piece = " ".join(words[start:start + size]).strip(".,;:()\"'")
        if MIN_LENGTH <= len(piece) and sum(c.isalpha() for c in piece) > 0.7 * len(piece):
            pieces.append(piece)
    rng.shuffle(pieces)
    return pieces[:count]


def held_out(title: str) -> bool:
    return int(hashlib.md5(title.encode("utf-8")).hexdigest(), 16) % HELD_OUT_EVERY == 0


def keyboard_mash(rng, count):
    letters = "qwertyuiopasdfghjklzxcvbnm"
    return [
        " ".join(
            "".join(rng.choice(letters) for _ in range(rng.randint(3, 8)))
            for _ in range(rng.randint(2, 6))
        )
        for _ in range(count)
    ]


def main():
    train = fetch_20newsgroups(subset="train", remove=("headers", "footers", "quotes")).data
    test = fetch_20newsgroups(subset="test", remove=("headers", "footers", "quotes")).data
    indian = indian_english()
    indian_train = sentences([text for title, text in indian.items() if not held_out(title)])
    indian_train += [title_text(title) for title in indian if not held_out(title)]
    indian_test = sentences([text for title, text in indian.items() if held_out(title)])
    indian_titles = [title_text(title) for title in indian if held_out(title) and len(title_text(title)) >= MIN_LENGTH]

    train_text = sentences(train) + indian_train * INDIAN_WEIGHT
    character_counts = Counter(c for text in train_text for c in characters(text))
    vocabulary = sorted(c for c, n in character_counts.items() if n >= MIN_CHARACTER_COUNT)

    def simplify(text):
        return [c if c in vocabulary else "?" for c in characters(text)]

    pair_counts = Counter()
    first_counts = Counter()
    for text in train_text:
        chars = simplify(text)
        pair_counts.update(zip(chars, chars[1:]))
        first_counts.update(chars[:-1])

    size = len(vocabulary) + 1
    log_probabilities = {
        first + second: math.log((pair_counts[(first, second)] + 1) / (first_counts[first] + size))
        for first in vocabulary + ["?"]
        for second in vocabulary + ["?"]
    }
    unseen = {
        first: math.log(1 / (first_counts[first] + size))
        for first in vocabulary + ["?"]
    }

    model = {"vocabulary": vocabulary, "pairs": log_probabilities, "unseen": unseen}

    rng = random.Random(42)
    american = sentences(test)
    rng.shuffle(american)
    american = american[:20000]

    # Typed form values are short (a name, a place, an item), and short
    # values are the hardest to judge, so the threshold is set on short
    # held-out pieces of both kinds of English (and held-out article
    # titles), using the stricter of the two.
    def scores(texts):
        return np.array([pair_score(text, model) for text in texts])

    american_short = scores(short_pieces(american, rng, 20000))
    indian_short = scores(short_pieces(indian_test, rng, 20000) + indian_titles)
    threshold = float(min(
        np.percentile(american_short, 100 * FALSE_ALARM_RATE),
        np.percentile(indian_short, 100 * FALSE_ALARM_RATE),
    ))

    american_sentences = scores(american)
    indian_sentences = scores(indian_test)
    titles = scores(indian_titles)
    mash_scores = scores(keyboard_mash(rng, 2000))

    def rate(values):
        return float((values < threshold).mean())

    model["threshold"] = threshold
    model["min_length"] = MIN_LENGTH
    model["trained_on"] = (
        f"20 Newsgroups training posts and {sum(not held_out(title) for title in indian)} English "
        f"Wikipedia articles on Indian topics with their titles ({len(train_text)} pieces, "
        f"Indian ones counted {INDIAN_WEIGHT} times)"
    )
    model["calibration"] = {
        "false_alarms_american_short_values": rate(american_short),
        "false_alarms_indian_short_values": rate(indian_short),
        "false_alarms_indian_names_and_places": rate(titles),
        "false_alarms_american_sentences": rate(american_sentences),
        "false_alarms_indian_sentences": rate(indian_sentences),
        "keyboard_mash_detected": rate(mash_scores),
        "held_out_counts": {
            "american_short_values": len(american_short), "indian_short_values": len(indian_short),
            "indian_names_and_places": len(titles), "american_sentences": len(american),
            "indian_sentences": len(indian_test), "keyboard_mash": len(mash_scores),
        },
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(model, separators=(",", ":")), encoding="utf-8")

    print(f"vocabulary: {len(vocabulary)} characters, trained on {len(train_text)} sentences")
    print(f"threshold {threshold:.3f}")
    print(json.dumps(model["calibration"], indent=1))
    print(f"saved {OUTPUT} ({OUTPUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
