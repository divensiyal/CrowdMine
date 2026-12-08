import math
import re
from collections import Counter

import numpy as np
import pandas as pd
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from app.services.ai_validation.base import Validator, make_finding
from app.services.ai_validation.numeric_anomaly import MIN_ROWS
from app.services.schema_validation import is_empty


# Texts this many typical spreads below the column's usual character
# likelihood (junk) or topic similarity (off-topic), or this far from the
# usual length, are flagged.
TEXT_Z_THRESHOLD = 3.5

# In a very uniform column the typical spread is tiny, so a distance in
# spreads alone would flag ordinary texts. Off-topic texts must also be
# at most half as similar to their neighbours as is typical, and texts of
# unusual length at least 5 times shorter or longer than typical (real
# forum posts vary much more in length than product reviews; chosen on
# the phase 5 development runs).
OFF_TOPIC_MAX_RELATIVE_SIMILARITY = 0.5
LENGTH_MIN_RATIO = 5

# Texts whose word content is at least this similar (cosine similarity of
# TF-IDF vectors) to an earlier text are near-copies of it.
DUPLICATE_MIN_SIMILARITY = 0.9

# Off-topic check: similarity to the nearest neighbours in a topic space
# learned with Latent Semantic Analysis.
NEIGHBOURS = 5
MAX_TOPICS = 50

# Similarities are computed in blocks of rows so large files do not need
# one huge matrix in memory.
BLOCK_SIZE = 500

# Typical signs of text saved in one encoding and read in another.
BROKEN_ENCODING = re.compile("â€|Ã[\u0080-¿]|Â[\u0080-¿]|�")


def _robust_z(values: np.ndarray) -> np.ndarray:
    # Signed: negative means below the column's usual value.
    median = np.median(values)
    spread = 1.4826 * np.median(np.abs(values - median))
    if spread == 0:
        spread = values.std()
    if spread == 0:
        return np.zeros(len(values))

    return (values - median) / spread


def _characters(text: str) -> list[str]:
    # Digits are treated alike so numbers do not look like junk.
    simplified = ["0" if character.isdigit() else character for character in text.lower()]
    return ["^"] + simplified + ["$"]


def character_likelihoods(texts: list[str]) -> np.ndarray:
    # A character-pair (bigram) language model learned from the column.
    # Each text is scored by the average log-probability of its character
    # pairs, with its own pairs left out so it cannot vouch for itself.
    pair_counts = Counter()
    first_counts = Counter()
    per_text = []

    for text in texts:
        characters = _characters(text)
        pairs = Counter(zip(characters, characters[1:]))
        firsts = Counter(characters[:-1])
        pair_counts.update(pairs)
        first_counts.update(firsts)
        per_text.append((pairs, firsts))

    vocabulary = len({character for pair in pair_counts for character in pair}) + 1
    scores = []

    for pairs, firsts in per_text:
        total = 0.0
        for (first, second), count in pairs.items():
            pair = pair_counts[(first, second)] - count
            first_total = first_counts[first] - firsts[first]
            # Add-one smoothing: unseen pairs get a small probability.
            total += count * math.log((pair + 1) / (first_total + vocabulary))
        scores.append(total / sum(pairs.values()))

    return np.array(scores)


def _block_similarities(vectors, block_size=BLOCK_SIZE):
    # Yields (start, block of cosine similarities against every row).
    for start in range(0, vectors.shape[0], block_size):
        block = vectors[start:start + block_size] @ vectors.T
        if hasattr(block, "toarray"):
            block = block.toarray()
        yield start, np.asarray(block)


class TextAnomalyValidator(Validator):
    name = "text_anomaly"
    description = (
        "AI-assisted checks on free-text columns learned from the file: a "
        "character language model for junk text, an LSA topic model for "
        "off-topic entries, near-duplicate detection, broken encoding and "
        "unusual length"
    )
    modalities = {"text"}

    def applies_to(self, profile: dict) -> tuple[bool, str]:
        columns = self.applicable_columns(profile)

        if not columns:
            return False, "No free-text columns in this file"

        if profile["row_count"] < MIN_ROWS:
            return False, (
                f"Only {profile['row_count']} rows; at least {MIN_ROWS} "
                "are needed to learn what normal text looks like"
            )

        return True, f"Applies to columns: {', '.join(columns)}"

    def run(
        self,
        table: pd.DataFrame,
        profile: dict,
        context: dict,
    ) -> list[dict]:
        findings = []

        for column in self.applicable_columns(profile):
            present = [
                (index, str(value).strip())
                for index, value in enumerate(table[column].tolist())
                if not is_empty(value)
            ]
            if len(present) < MIN_ROWS:
                continue

            rows = [index + 1 for index, _ in present]
            texts = [text for _, text in present]

            findings.extend(self._encoding_findings(column, rows, texts, context))
            findings.extend(self._junk_findings(column, rows, texts, context))
            findings.extend(self._length_findings(column, rows, texts, context))
            findings.extend(self._topic_and_duplicate_findings(column, rows, texts, context))

        return findings

    def _encoding_findings(self, column, rows, texts, context) -> list[dict]:
        findings = []

        for row, text in zip(rows, texts):
            match = BROKEN_ENCODING.search(text)
            if match is None:
                continue

            findings.append(_finding(
                check="broken_encoding",
                row=row,
                field=column,
                message=(
                    f"{column} contains '{match.group()}', a typical sign of text "
                    f"saved in one encoding and read in another: '{_preview(text)}'"
                ),
                score=None,
                score_type=None,
                action="Re-save the text as UTF-8 or correct the damaged characters",
                context=context,
            ))

        return findings

    def _junk_findings(self, column, rows, texts, context) -> list[dict]:
        deviations = _robust_z(character_likelihoods(texts))
        findings = []

        for row, text, deviation in zip(rows, texts, deviations):
            if deviation >= -TEXT_Z_THRESHOLD:
                continue

            findings.append(_finding(
                check="text_junk",
                row=row,
                field=column,
                message=(
                    f"{column}='{_preview(text)}' uses character combinations that "
                    f"are rare in this column ({-deviation:.1f} typical spreads "
                    "below normal); it may be junk, keyboard mashing or a "
                    "different language"
                ),
                score=round(float(-deviation), 2),
                score_type="character_likelihood_deviation",
                action="Check whether this text is meaningful",
                context=context,
            ))

        return findings

    def _length_findings(self, column, rows, texts, context) -> list[dict]:
        lengths = np.array([len(text) for text in texts], dtype=float)
        deviations = _robust_z(np.log(lengths))
        typical = int(np.median(lengths))
        findings = []

        for row, text, length, deviation in zip(rows, texts, lengths, deviations):
            ratio = max(length / typical, typical / length) if typical else 1
            if abs(deviation) <= TEXT_Z_THRESHOLD or ratio < LENGTH_MIN_RATIO:
                continue

            findings.append(_finding(
                check="text_length",
                row=row,
                field=column,
                message=(
                    f"{column} is {int(length)} characters long, but entries are "
                    f"typically about {typical}: '{_preview(text)}'"
                ),
                score=round(float(abs(deviation)), 2),
                score_type="length_deviation",
                action="Check whether this entry is complete and on its own",
                context=context,
            ))

        return findings

    def _topic_and_duplicate_findings(self, column, rows, texts, context) -> list[dict]:
        vectorizer = TfidfVectorizer(stop_words="english", sublinear_tf=True)

        try:
            word_vectors = vectorizer.fit_transform(texts)
        except ValueError:
            # Only stop words or no words at all: nothing to compare.
            return []

        findings = []

        # Near-copies: compare each text with the texts before it.
        for start, block in _block_similarities(word_vectors):
            for offset, similarities in enumerate(block):
                index = start + offset
                if index == 0:
                    continue

                earlier = similarities[:index]
                best = int(np.argmax(earlier))
                if earlier[best] < DUPLICATE_MIN_SIMILARITY:
                    continue

                findings.append(_finding(
                    check="text_near_duplicate",
                    row=rows[index],
                    field=column,
                    message=(
                        f"{column} in this row is {earlier[best]:.0%} similar to row "
                        f"{rows[best]}: '{_preview(texts[index])}'"
                    ),
                    score=round(float(earlier[best]), 3),
                    score_type="text_similarity",
                    action=f"Check whether this entry was copied from row {rows[best]}",
                    context=context,
                ))

        # Off-topic: similarity to the nearest neighbours in topic space.
        topics = min(MAX_TOPICS, word_vectors.shape[1] - 1, len(texts) - 1)
        if topics < 2:
            return findings

        topic_vectors = normalize(
            TruncatedSVD(n_components=topics, random_state=42).fit_transform(word_vectors)
        )

        neighbour_similarity = np.zeros(len(texts))
        for start, block in _block_similarities(topic_vectors):
            for offset, similarities in enumerate(block):
                similarities = np.delete(similarities, start + offset)
                nearest = np.sort(similarities)[-NEIGHBOURS:]
                neighbour_similarity[start + offset] = nearest.mean()

        deviations = _robust_z(neighbour_similarity)
        typical_similarity = np.median(neighbour_similarity)
        for index, deviation in enumerate(deviations):
            if (
                deviation >= -TEXT_Z_THRESHOLD
                or neighbour_similarity[index] > OFF_TOPIC_MAX_RELATIVE_SIMILARITY * typical_similarity
            ):
                continue

            findings.append(_finding(
                check="text_off_topic",
                row=rows[index],
                field=column,
                message=(
                    f"{column}='{_preview(texts[index])}' shares few topics with the "
                    f"other entries (similarity to its {NEIGHBOURS} closest entries "
                    f"{neighbour_similarity[index]:.2f}, typical "
                    f"{np.median(neighbour_similarity):.2f})"
                ),
                score=round(float(-deviation), 2),
                score_type="topic_similarity_deviation",
                action="Check whether this entry belongs in this dataset",
                context=context,
            ))

        return findings


def _preview(text: str, length: int = 60) -> str:
    return text if len(text) <= length else text[:length] + "..."


def _finding(check, row, field, message, score, score_type, action, context):
    if row in context.get("invalid_rows", set()):
        message += ". This row also failed the schema rule checks"

    return make_finding(
        check=check,
        status="review",
        message=message,
        method=TextAnomalyValidator.name,
        row=row,
        field=field,
        score=score,
        score_type=score_type,
        recommended_action=action,
    )
