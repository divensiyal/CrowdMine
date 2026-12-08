"""Tunes and tests the image subject check on the labelled photo set.

Run from the backend folder after `python -m evaluation.build_photo_benchmark`
(and with the CLIP models in backend/ai_models/):

    python -m evaluation.tune_image_subject

Every subject in the photo set plays the requested subject in turn
("Photos of mugs"). A photo of that subject should pass; a photo of
anything else should be flagged (pairs where either answer is defensible,
such as mug and cup, are not scored). Settings are chosen on the "tune"
photos only; results are reported on the "test" photos, which were never
used to choose anything.

For "learning from the request's photos", a subject's tune photos play
the photos already collected for the request, and its test photos the new
uploads.

Writes evaluation/image_subject_results.md and .json.
"""

import csv
import itertools
import json
from pathlib import Path

import numpy as np
from PIL import Image

from app.services.ai_validation.image_subject import VOCABULARY, ClipModel, article

ROOT = Path(__file__).resolve().parent
PHOTOS = ROOT / "photo_benchmark"
MODELS_DIR = ROOT.parent / "ai_models"
MODELS = {
    "B/32": "clip-vit-base-patch32",
    "B/16": "clip-vit-base-patch16",
    "L/14": "clip-vit-large-patch14",
}
LOGIT_SCALE = 100.0

TEMPLATES = {
    "one prompt": ["a photo of {}."],
    "8 prompts": [
        "a photo of {}.", "a close-up photo of {}.", "a bright photo of {}.", "a cropped photo of {}.",
        "a good photo of {}.", "a photo of the {}.", "a photo of one {}.", "a low resolution photo of {}.",
    ],
}

# The settings searched on the tune photos.
GRID = {
    "min_probability": [0.02, 0.03, 0.05, 0.08, 0.12],
    "dominant_other": [0.3, 0.5, 1.01],   # 1.01 = rule off
    "dominance_ratio": [2.0, 4.0, 8.0],
}
# The setting chosen on the tune photos is the one with the best balance
# (share of other photos caught) - (share of the subject's own photos
# flagged): a wrongly flagged good photo counts as much as a missed bad
# one. (An earlier rule, "catch the most while flagging at most 10% of
# good photos", used up nearly all of that 10%.)


# The settings the live check used before this tuning.
CURRENT = {"min_probability": 0.05, "dominant_other": 0.3, "dominance_ratio": 4.0}


def load_labels():
    # Only photos checked by eye to really show their subject
    # (evaluation/photo_benchmark_review.json lists the others).
    with (PHOTOS / "labels.csv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    excluded = json.loads((ROOT / "photo_benchmark_review.json").read_text(encoding="utf-8"))["excluded"]
    rows = [
        row for row in rows
        if int(Path(row["file"]).stem) not in excluded.get(row["subject"], [])
    ]
    related = {frozenset(pair) for pair in json.loads((PHOTOS / "related.json").read_text())}
    return rows, related


def embed_photos(model: ClipModel, key: str, rows) -> np.ndarray:
    # Cached per photo file, so changing which photos are used does not
    # mean embedding them all again.
    cache = PHOTOS / f"embeddings_{key.replace('/', '')}.npz"
    stored = dict(np.load(cache)) if cache.is_file() else {}
    missing = [row["file"] for row in rows if row["file"] not in stored]
    if missing:
        for name, vector in zip(missing, model.embed_images([Image.open(PHOTOS / name) for name in missing])):
            stored[name] = vector
        np.savez(cache, **stored)
    return np.array([stored[row["file"]] for row in rows])


def text_vectors(model: ClipModel, labels: list[str], templates: list[str]) -> np.ndarray:
    vectors = []
    for label in labels:
        each = model.embed_texts([template.format(article(label)) for template in templates])
        mean = each.mean(axis=0)
        vectors.append(mean / np.linalg.norm(mean))
    return np.array(vectors)


def shares_for(images: np.ndarray, subject_vector: np.ndarray, others: np.ndarray) -> tuple:
    texts = np.vstack([subject_vector[None, :], others])
    logits = LOGIT_SCALE * images @ texts.T
    probabilities = np.exp(logits - logits.max(axis=1, keepdims=True))
    probabilities /= probabilities.sum(axis=1, keepdims=True)
    return probabilities[:, 0], probabilities[:, 1:].max(axis=1)


def flagged(subject_share, other_share, setting):
    unlikely = subject_share < setting["min_probability"]
    dominated = (other_share >= setting["dominant_other"]) & (other_share >= setting["dominance_ratio"] * subject_share)
    return unlikely | dominated


def evaluate(rows, related, images, subject_vectors, other_vectors_for, setting, split,
             prototypes=None, rescue=None):
    # Returns false flags on photos of the requested subject, and the share
    # of other photos caught (all, and lookalikes in the same group).
    index = [i for i, row in enumerate(rows) if row["split"] == split]
    labels = np.array([rows[i]["subject"] for i in index])
    vectors = images[index]
    own_total = own_flagged = other_total = other_caught = 0

    for subject, subject_vector in subject_vectors.items():
        subject_share, other_share = shares_for(vectors, subject_vector, other_vectors_for(subject))
        flags = flagged(subject_share, other_share, setting)

        if prototypes is not None and subject in prototypes:
            prototype, floor = prototypes[subject]
            similar = vectors @ prototype >= floor
            if rescue in ("rescue", "both"):
                flags = flags & ~similar
            if rescue == "both":
                flags = flags | ~similar

        for label, flag in zip(labels, flags):
            if label == subject:
                own_total += 1
                own_flagged += int(flag)
            elif frozenset((label, subject)) not in related:
                other_total += 1
                other_caught += int(flag)

    return {
        "false_flags": own_flagged / own_total,
        "caught": other_caught / other_total,
        "photos_of_subject": own_total,
        "other_photos": other_total,
    }


def main():
    rows, related = load_labels()
    subjects = sorted({row["subject"] for row in rows})
    print(f"{len(rows)} photos, {len(subjects)} subjects "
          f"({sum(row['split'] == 'tune' for row in rows)} tune / {sum(row['split'] == 'test' for row in rows)} test)")

    results = []

    for key, folder in MODELS.items():
        path = MODELS_DIR / folder
        if not (path / "vision_model_quantized.onnx").is_file():
            print(f"{key}: not downloaded, skipped")
            continue

        model = ClipModel(path)
        images = embed_photos(model, key, rows)

        for prompt_name, templates in TEMPLATES.items():
            # The everyday things a photo is compared against, as in the
            # real check: the fixed vocabulary minus the requested subject.
            vocabulary_vectors = dict(zip(VOCABULARY, text_vectors(model, list(VOCABULARY), templates)))
            subject_vectors = dict(zip(subjects, text_vectors(model, subjects, templates)))

            def other_vectors_for(subject):
                return np.array([vector for label, vector in vocabulary_vectors.items() if label != subject])

            # Choose the setting on the tune photos.
            best = None
            for values in itertools.product(*GRID.values()):
                setting = dict(zip(GRID.keys(), values))
                score = evaluate(rows, related, images, subject_vectors, other_vectors_for, setting, "tune")
                balance = score["caught"] - score["false_flags"]
                if best is None or balance > best[1]["caught"] - best[1]["false_flags"]:
                    best = (setting, score)

            if best is None:
                print(f"{key} {prompt_name}: no setting found")
                continue

            setting, tune_score = best
            test_score = evaluate(rows, related, images, subject_vectors, other_vectors_for, setting, "test")

            if key == "B/32" and prompt_name == "one prompt":
                before = evaluate(rows, related, images, subject_vectors, other_vectors_for, CURRENT, "test")
                results.append({"model": key, "prompts": prompt_name, "variant": "settings before tuning",
                                "setting": CURRENT, "tune": None, "test": before})
                print(f"{key:5s} {prompt_name:10s} {'settings before tuning':45s} test: false flags "
                      f"{before['false_flags']:.1%}, caught {before['caught']:.1%}", flush=True)

            # Learning from the request's photos: the tune photos of each
            # subject are the photos already collected.
            prototypes = {}
            for subject in subjects:
                collected = np.array([images[i] for i, row in enumerate(rows)
                                      if row["subject"] == subject and row["split"] == "tune"])
                if len(collected) < 3:
                    continue
                prototype = collected.mean(axis=0)
                prototype /= np.linalg.norm(prototype)
                # How close accepted photos usually are to the others
                # (leave-one-out), so a new photo can be compared fairly.
                leave_one_out = []
                for i in range(len(collected)):
                    rest = np.delete(collected, i, axis=0).mean(axis=0)
                    leave_one_out.append(float(collected[i] @ (rest / np.linalg.norm(rest))))
                prototypes[subject] = (prototype, float(np.percentile(leave_one_out, 25)))

            rescued = evaluate(rows, related, images, subject_vectors, other_vectors_for, setting, "test",
                               prototypes, "rescue")
            both = evaluate(rows, related, images, subject_vectors, other_vectors_for, setting, "test",
                            prototypes, "both")

            for variant, score in [("text only", test_score), ("+ trust photos like the collected ones", rescued),
                                   ("+ also flag photos unlike the collected ones", both)]:
                results.append({"model": key, "prompts": prompt_name, "variant": variant,
                                "setting": setting, "tune": tune_score, "test": score})
                print(f"{key:5s} {prompt_name:10s} {variant:45s} test: false flags {score['false_flags']:.1%}, "
                      f"caught {score['caught']:.1%}   (setting {setting})", flush=True)

    (ROOT / "image_subject_results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")

    lines = [
        "# Image subject check: tuning and test results",
        "",
        f"{len(rows)} Wikimedia Commons photos of {len(subjects)} subjects, split in half by file contents. "
        "Each subject plays the requested subject in turn. Settings were chosen on the tune half "
        "(best balance of other photos caught minus the subject's own photos flagged); "
        "the numbers below are on the test half only.",
        "",
        "| Model | Prompts | Variant | Subject's own photos flagged | Other photos caught | Setting |",
        "|---|---|---|---|---|---|",
    ]
    for result in results:
        lines.append(
            f"| {result['model']} | {result['prompts']} | {result['variant']} | "
            f"{result['test']['false_flags']:.1%} | {result['test']['caught']:.1%} | "
            f"min {result['setting']['min_probability']}, dominant {result['setting']['dominant_other']}, "
            f"ratio {result['setting']['dominance_ratio']} |"
        )
    (ROOT / "image_subject_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("saved evaluation/image_subject_results.md")


if __name__ == "__main__":
    main()
