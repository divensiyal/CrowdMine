"""Does each image show what the request asks for?

Uses CLIP, an open image-text model trained on about 400 million images
from the internet paired with their captions. CLIP places an image and a
sentence in the same space, so "is this a photo of a mug?" becomes "is
the image close to the sentence 'a photo of a mug'?". It runs locally
through ONNX Runtime (no PyTorch, no internet access when checking).

Two sizes of CLIP are used, chosen by testing on 362 real photos of 45
subjects checked by eye (evaluation/image_subject_results.md):
- up to ACCURATE_MAX_IMAGES photos: the large model (ViT-L/14), which
  wrongly flags about half as many correct photos, at about 1 s a photo;
- larger batches: the fast model (ViT-B/32), about 0.07 s a photo.
Each has its own thresholds, tuned on half of the photos and tested on
the other half.

The model files are downloaded once with `python -m evaluation.download_clip`
(about 150 MB for the fast model, 430 MB for the large one). Without the
fast model this check is skipped and says so; without the large one the
fast model is used for everything.
"""

import hashlib
import io
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from app.services.ai_validation.base import make_finding

MODELS_DIR = Path(os.getenv("CROWDMINE_AI_MODELS", Path(__file__).resolve().parents[3] / "ai_models"))
MODEL_FILES = ("vision_model_quantized.onnx", "text_model_quantized.onnx", "tokenizer.json")


@dataclass(frozen=True)
class ModelSetting:
    folder: str
    # Flag when the requested subject gets less than this share of the
    # probability among the subject and the everyday things below...
    min_probability: float
    # ...or when one other thing clearly dominates: at least this likely
    # and `dominance_ratio` times the subject (catches lookalikes such as a
    # teapot sent to a mug request).
    dominant_other: float
    dominance_ratio: float


# Chosen on the "tune" half of the reviewed photos for the best balance of
# wrong photos caught and correct photos wrongly flagged. On the other
# half, which played no part in choosing: the large model wrongly flagged
# 2.9% of correct photos and caught 99.1% of wrong ones; the fast one 3.4%
# and 96.9% (it does best without the dominance rule: 1.01 can never be
# reached). Before this tuning the check flagged 10.9% and caught 99.2%.
ACCURATE = ModelSetting("clip-vit-large-patch14", 0.02, 0.5, 8.0)
FAST = ModelSetting("clip-vit-base-patch32", 0.02, 1.01, 8.0)
ACCURATE_MAX_IMAGES = 20

# Several phrasings of each label, averaged: a standard way to make CLIP
# steadier than a single "a photo of a ...".
TEMPLATES = (
    "a photo of {}.", "a close-up photo of {}.", "a bright photo of {}.", "a cropped photo of {}.",
    "a good photo of {}.", "a photo of the {}.", "a photo of one {}.", "a low resolution photo of {}.",
)

# The fast model's folder, kept for the download script.
MODEL_DIR = MODELS_DIR / FAST.folder

IMAGE_SIZE = 224
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
# CLIP's own scale for turning similarities into probabilities.
LOGIT_SCALE = 100.0

# A clear mismatch is a problem; the lookalike cases are for review.
CONFIDENT_OTHER = 0.5

# Everyday things an image might show instead. The requested subject is
# always added; this list only has to cover common wrong uploads.
VOCABULARY = (
    "mug", "cup", "teapot", "wine glass", "bottle", "bowl", "plate", "vase", "jar", "kettle",
    "spoon", "fork", "knife", "pan", "toaster", "microwave", "refrigerator", "sink",
    "cat", "dog", "horse", "bird", "cow", "sheep", "goat", "pig", "chicken", "elephant", "bear",
    "zebra", "giraffe", "lion", "tiger", "monkey", "rabbit", "fish", "insect", "butterfly", "snake",
    "person", "man", "woman", "child", "baby", "face", "hand", "crowd",
    "car", "bicycle", "motorcycle", "bus", "truck", "train", "airplane", "boat", "road", "traffic light",
    "laptop", "computer keyboard", "computer mouse", "mobile phone", "television", "camera",
    "remote control", "headphones", "watch", "clock",
    "shoe", "sneaker", "boot", "bag", "backpack", "handbag", "umbrella", "hat", "shirt", "dress",
    "trousers", "jacket", "glasses", "jewellery", "toy", "ball", "doll",
    "banana", "apple", "orange", "grapes", "strawberry", "carrot", "broccoli", "tomato",
    "sandwich", "pizza", "cake", "bread", "rice", "salad", "food", "drink",
    "chair", "sofa", "bed", "table", "desk", "book", "lamp", "door", "window", "shelf",
    "plant", "flower", "tree", "leaf", "grass", "garden", "forest",
    "building", "house", "street", "city", "bridge", "room", "kitchen", "office",
    "landscape", "mountain", "beach", "sea", "river", "sky", "snow", "desert",
    "galaxy", "nebula", "moon", "sunset",
    "document", "receipt", "screenshot", "text", "chart", "map", "drawing", "cartoon", "logo",
    "blank image", "pattern",
)

GENERIC_WORDS = {
    "photo", "photos", "photograph", "photographs", "image", "images", "picture", "pictures",
    "pic", "pics", "snapshot", "snapshots", "shot", "shots", "scan", "scans", "jpg", "jpeg",
    "png", "clear", "good", "high", "quality", "resolution", "real", "sample", "samples",
    "a", "an", "the", "some", "any", "various", "different", "many", "several", "your",
    "of", "one", "each", "single",
}
LEADING_WORDS = {"a", "an", "the", "some", "any", "various", "different", "many", "several",
                 "clear", "real", "your", "assorted", "everyday", "everyday's",
                 "one", "single", "each", "every", "only", "just"}

SUBJECT_PATTERN = re.compile(
    r"\b(?:photos?|photographs?|images?|pictures?|pics|snapshots?|shots?|scans?)\s+of\s+"
    r"(.+?)(?=\s+(?:with|taken|in|on|at|from|for|that|which|where|showing|uploaded|under|"
    r"along|including|against|by)\b|[,.;:()!?\n]|$)",
    re.IGNORECASE,
)
SPLIT_PATTERN = re.compile(r"\s*(?:,|/|&|\band\b|\bor\b)\s*", re.IGNORECASE)


def singular(word: str) -> str:
    # Good enough for subject nouns: "mugs" -> "mug", "boxes" -> "box",
    # "berries" -> "berry"; "glass" and "bus" are left alone.
    if len(word) <= 3 or word.endswith(("ss", "us", "is")):
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "xes", "sses", "zes", "oes")):
        return word[:-2]
    if word.endswith("s"):
        return word[:-1]
    return word


def _clean_term(phrase: str) -> str | None:
    words = re.findall(r"[a-z][a-z'-]*", phrase.lower())
    while words and words[0] in LEADING_WORDS:
        words.pop(0)
    words = words[:4]
    if not words or all(word in GENERIC_WORDS for word in words):
        return None
    words[-1] = singular(words[-1])
    return " ".join(words)


def subjects_from_request(title: str | None, description: str | None,
                          field_descriptions: list[str] = ()) -> list[str]:
    # What the images should show, from phrases like "Photos of mugs" in
    # the request or an image field's description. A short image field
    # description ("Mug", "A clear photo of the mug") also counts.
    subjects = []

    def add(phrase):
        for part in SPLIT_PATTERN.split(phrase):
            term = _clean_term(part)
            if term and term not in subjects:
                subjects.append(term)

    for text in [title, description, *field_descriptions]:
        for match in SUBJECT_PATTERN.finditer(str(text or "")):
            add(match.group(1))

    for text in field_descriptions:
        words = re.findall(r"[a-z][a-z'-]*", str(text or "").lower())
        if 0 < len(words) <= 4 and not SUBJECT_PATTERN.search(str(text)):
            add(" ".join(word for word in words if word not in GENERIC_WORDS))

    return subjects[:5]


def article(term: str) -> str:
    return f"an {term}" if term[:1] in "aeiou" else f"a {term}"


def _installed(setting: ModelSetting) -> bool:
    return all((MODELS_DIR / setting.folder / name).is_file() for name in MODEL_FILES)


def model_available() -> bool:
    return _installed(FAST) or _installed(ACCURATE)


def setting_for(count: int) -> ModelSetting:
    # The accurate model for a few photos, the fast one for big batches.
    if _installed(ACCURATE) and (count <= ACCURATE_MAX_IMAGES or not _installed(FAST)):
        return ACCURATE
    return FAST


class ClipModel:
    def __init__(self, folder: Path = MODEL_DIR):
        import onnxruntime
        from tokenizers import Tokenizer

        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3
        providers = ["CPUExecutionProvider"]
        self.vision = onnxruntime.InferenceSession(
            str(folder / "vision_model_quantized.onnx"), options, providers=providers)
        self.text = onnxruntime.InferenceSession(
            str(folder / "text_model_quantized.onnx"), options, providers=providers)
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self._text_cache = {}

    @staticmethod
    def _pixels(image: Image.Image) -> np.ndarray:
        # CLIP's preprocessing: shortest side to 224, centre crop, normalise.
        image = image.convert("RGB")
        width, height = image.size
        scale = IMAGE_SIZE / min(width, height)
        image = image.resize(
            (max(IMAGE_SIZE, round(width * scale)), max(IMAGE_SIZE, round(height * scale))),
            Image.Resampling.BICUBIC,
        )
        width, height = image.size
        left, top = (width - IMAGE_SIZE) // 2, (height - IMAGE_SIZE) // 2
        image = image.crop((left, top, left + IMAGE_SIZE, top + IMAGE_SIZE))
        array = (np.asarray(image, dtype=np.float32) / 255 - MEAN) / STD
        return array.transpose(2, 0, 1)

    def embed_images(self, images: list[Image.Image], batch: int = 16) -> np.ndarray:
        rows = []
        for start in range(0, len(images), batch):
            pixels = np.stack([self._pixels(image) for image in images[start:start + batch]])
            rows.append(self.vision.run(None, {"pixel_values": pixels})[0])
        vectors = np.concatenate(rows)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        for text in texts:
            if text not in self._text_cache:
                ids = self.tokenizer.encode(text).ids[:77]
                vector = self.text.run(None, {"input_ids": np.array([ids], dtype=np.int64)})[0][0]
                self._text_cache[text] = vector / np.linalg.norm(vector)
        return np.stack([self._text_cache[text] for text in texts])

    def label_vectors(self, labels: list[str]) -> np.ndarray:
        # One vector per label: its phrasings averaged.
        vectors = []
        for label in labels:
            mean = self.embed_texts([template.format(article(label)) for template in TEMPLATES]).mean(axis=0)
            vectors.append(mean / np.linalg.norm(mean))
        return np.array(vectors)


@lru_cache(maxsize=2)
def load_model(folder: str = FAST.folder) -> ClipModel:
    return ClipModel(MODELS_DIR / folder)


@lru_cache(maxsize=2)
def vocabulary_vectors(folder: str) -> np.ndarray:
    # The everyday things' vectors never change, so they are worked out
    # once and saved next to the model.
    key = hashlib.md5("|".join(VOCABULARY + TEMPLATES).encode("utf-8")).hexdigest()[:12]
    cache = MODELS_DIR / folder / f"vocabulary_{key}.npy"
    if cache.is_file():
        return np.load(cache)
    vectors = load_model(folder).label_vectors(list(VOCABULARY))
    try:
        np.save(cache, vectors)
    except OSError:
        pass
    return vectors


def subject_findings(images: list[tuple[int, str, str, bytes]], subjects: list[str]) -> tuple[list[dict], set[int]]:
    """images: (row, field, name, file bytes). Returns the findings and the
    rows whose subject was checked."""
    readable = []
    for row, field, name, data in images:
        try:
            readable.append((row, field, name, Image.open(io.BytesIO(data))))
        except Exception:
            continue  # unreadable files are already reported by image_anomaly

    if not readable or not subjects:
        return [], set()

    setting = setting_for(len(readable))
    model = load_model(setting.folder)
    others = [index for index, label in enumerate(VOCABULARY) if label not in subjects]
    labels = list(subjects) + [VOCABULARY[index] for index in others]
    texts = np.vstack([model.label_vectors(list(subjects)), vocabulary_vectors(setting.folder)[others]])
    vectors = model.embed_images([image for *_, image in readable])

    logits = LOGIT_SCALE * vectors @ texts.T
    probabilities = np.exp(logits - logits.max(axis=1, keepdims=True))
    probabilities /= probabilities.sum(axis=1, keepdims=True)

    wanted = " or ".join(article(subject) for subject in subjects)
    findings = []

    for (row, field, name, _), shares in zip(readable, probabilities):
        subject_share = float(shares[:len(subjects)].sum())
        other = int(np.argmax(shares[len(subjects):])) + len(subjects)
        other_share = float(shares[other])

        unlikely = subject_share < setting.min_probability
        dominated = other_share >= setting.dominant_other and other_share >= setting.dominance_ratio * subject_share
        if not (unlikely or dominated):
            continue

        findings.append(make_finding(
            check="image_wrong_subject",
            status="fail" if unlikely and other_share >= CONFIDENT_OTHER else "review",
            method="image_subject",
            row=row,
            field=field,
            message=(
                f"{field}='{name}' does not look like {wanted}: it looks like "
                f"{article(labels[other])} ({other_share:.0%} likely; "
                f"{subject_share:.0%} for what was asked)"
            ),
            score=round(subject_share, 4),
            score_type="subject_probability",
            recommended_action=f"Replace it with a photo of {wanted}, as the request asks",
        ))

    return findings, {row for row, *_ in readable}
