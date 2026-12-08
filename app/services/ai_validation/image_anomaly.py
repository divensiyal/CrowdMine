import io

import numpy as np
import pandas as pd
from PIL import Image, UnidentifiedImageError
from sklearn.ensemble import IsolationForest

from app.services.ai_validation.base import Validator, make_finding
from app.services.ai_validation.numeric_anomaly import (
    MIN_ANOMALY_SCORE,
    MIN_ROWS,
    N_ESTIMATORS,
    RANDOM_STATE,
)
from app.services.image_archive import ArchiveError, ImageArchive
from app.services.schema_validation import is_empty


# Images are measured at this size (longest side) so sharpness and
# features are comparable between large and small photos.
WORKING_SIZE = 512

# Absolute limits that apply even to a single image.
MIN_SIDE_PIXELS = 32
# Sharpness below this is heavy blur in any image set we measured (sharp
# photos, faces and digit scans all scored 11.5 or more; heavily blurred
# photos and faces 3.1 or less). Used only when there are too few images
# to compare with each other.
ABSOLUTE_BLUR_SHARPNESS = 5
DARK_BRIGHTNESS = 20     # average brightness, 0 (black) to 255 (white)
BRIGHT_BRIGHTNESS = 235
BLANK_CONTRAST = 3       # brightness spread; near 0 means one flat colour

# Compared with the rest of the set: this many typical spreads from the
# set's usual value AND at most half of it (chosen on the phase 5
# development runs; stricter values missed blurred faces and digits).
SET_Z_THRESHOLD = 2.5
SET_MAX_RATIO = 0.5

# Two images are near-duplicates (resized, recompressed or retouched
# copies) when their 64-bit perceptual fingerprints differ in at most this
# many bits AND their 16x16 brightness layouts correlate at least this
# strongly. The fingerprint alone confuses different photos that share a
# layout (an object centred on a plain background); brightening a copy
# keeps its layout correlation near 1.
DUPLICATE_MAX_BITS = 6
DUPLICATE_MIN_LAYOUT_CORRELATION = 0.995

# Images have about 90 features and sets are often small, so the "unlike
# the others" check uses the stricter far-out fence: Q3 + 3 x IQR.
IMAGE_IQR_MULTIPLIER = 3.0


def _robust_z(values: np.ndarray) -> np.ndarray:
    median = np.median(values)
    spread = 1.4826 * np.median(np.abs(values - median))
    if spread == 0:
        spread = values.std()
    if spread == 0:
        return np.zeros(len(values))

    return (values - median) / spread


def difference_hash(image: Image.Image) -> np.ndarray:
    # dHash: shrink to 9x8 grey pixels and record, for each pixel, whether
    # it is brighter than its right-hand neighbour. Gives 64 bits that
    # survive resizing, recompression and small colour changes.
    small = np.asarray(image.convert("L").resize((9, 8), Image.Resampling.LANCZOS), dtype=float)
    return (small[:, 1:] > small[:, :-1]).flatten()


def measure_image(data: bytes) -> dict:
    # Raises if the file is not a readable image.
    with Image.open(io.BytesIO(data)) as probe:
        probe.verify()

    with Image.open(io.BytesIO(data)) as opened:
        opened.load()
        image = opened.convert("RGB")

    width, height = image.size
    work = image.copy()
    work.thumbnail((WORKING_SIZE, WORKING_SIZE))
    grey = np.asarray(work.convert("L"), dtype=float)

    # Sharpness: variance of the Laplacian (an edge detector). Blurry
    # images have weak edges, so the variance is low.
    if min(grey.shape) >= 3:
        laplacian = (
            grey[:-2, 1:-1] + grey[2:, 1:-1] + grey[1:-1, :-2] + grey[1:-1, 2:]
            - 4 * grey[1:-1, 1:-1]
        )
        sharpness = float(laplacian.var())
        edge_density = float((np.abs(laplacian) > 20).mean())
    else:
        sharpness, edge_density = 0.0, 0.0

    colours = np.asarray(work, dtype=float)
    colour_histogram = np.concatenate([
        np.histogram(colours[:, :, channel], bins=8, range=(0, 256))[0]
        for channel in range(3)
    ]) / grey.size
    thumbnail = np.asarray(work.convert("L").resize((8, 8)), dtype=float).flatten() / 255

    # Brightness pattern at 16x16, standardised so that brightening or
    # darkening the whole image does not change it.
    layout = np.asarray(work.convert("L").resize((16, 16), Image.Resampling.LANCZOS), dtype=float).flatten()
    layout = (layout - layout.mean()) / (layout.std() + 1e-9)

    return {
        "width": width,
        "height": height,
        "brightness": float(grey.mean()),
        "contrast": float(grey.std()),
        "sharpness": sharpness,
        "hash": difference_hash(image),
        "layout": layout,
        # Content features for the "unlike the others" model: colours,
        # brightness, edges, shape and a tiny 8x8 layout.
        "features": np.concatenate([
            colour_histogram,
            [grey.mean() / 255, grey.std() / 255, edge_density, np.log(width / height)],
            thumbnail,
        ]),
    }


class ImageAnomalyValidator(Validator):
    name = "image_anomaly"
    description = (
        "AI-assisted checks on uploaded images: unreadable files, size, "
        "blur, exposure, perceptual-hash near-duplicates, and an Isolation "
        "Forest that flags images unlike the rest of the set"
    )
    modalities = {"image_reference"}

    def applies_to(self, profile: dict) -> tuple[bool, str]:
        columns = self.applicable_columns(profile)

        if not columns:
            return False, "No image columns in this file"

        if not profile.get("image_archive"):
            return False, (
                "Image names were found but the images themselves were not "
                "uploaded (upload a ZIP), so their content cannot be checked"
            )

        return True, f"Applies to columns: {', '.join(columns)}"

    def run(
        self,
        table: pd.DataFrame,
        profile: dict,
        context: dict,
    ) -> list[dict]:
        findings = []

        with ImageArchive(context["image_archive"]) as archive:
            for column in self.applicable_columns(profile):
                measured = {}

                for index, reference in enumerate(table[column].tolist()):
                    if is_empty(reference):
                        continue

                    row = index + 1
                    name = archive.resolve(reference)

                    if name is None:
                        findings.append(_finding(
                            "image_missing", "fail", row, column,
                            f"{column}='{reference}' is not in the uploaded ZIP",
                            "Add the image to the ZIP or correct its name", context,
                        ))
                        continue

                    try:
                        measured[row] = (reference, measure_image(archive.read(name)))
                    except (UnidentifiedImageError, OSError, ValueError, ArchiveError,
                            Image.DecompressionBombError, SyntaxError) as error:
                        findings.append(_finding(
                            "image_unreadable", "fail", row, column,
                            f"{column}='{reference}' could not be opened as an image: "
                            + (
                                "the file is damaged or is not an image"
                                if isinstance(error, UnidentifiedImageError)
                                else str(error)
                            ),
                            "Replace this file with a valid image", context,
                        ))

                findings.extend(self._single_image_findings(
                    column, measured, context, small_set=len(measured) < MIN_ROWS
                ))

                if len(measured) >= MIN_ROWS:
                    findings.extend(self._set_findings(column, measured, context))

        return findings

    def _single_image_findings(self, column, measured, context, small_set=False) -> list[dict]:
        findings = []

        for row, (reference, m) in measured.items():
            if small_set and m["sharpness"] < ABSOLUTE_BLUR_SHARPNESS and m["contrast"] >= BLANK_CONTRAST:
                findings.append(_finding(
                    "image_blurry", "review", row, column,
                    f"{column}='{reference}' looks heavily blurred (sharpness "
                    f"{m['sharpness']:.1f}; sharp images score well above "
                    f"{ABSOLUTE_BLUR_SHARPNESS})",
                    "Check whether a sharper image is available", context,
                    score=round(float(m["sharpness"]), 2), score_type="sharpness",
                ))

            if min(m["width"], m["height"]) < MIN_SIDE_PIXELS:
                findings.append(_finding(
                    "image_too_small", "review", row, column,
                    f"{column}='{reference}' is only {m['width']}x{m['height']} pixels",
                    "Check whether a full-size image should be uploaded", context,
                ))

            # A nearly black or white photo is reported as dark or bright,
            # which tells the contributor more than "blank".
            if m["brightness"] < DARK_BRIGHTNESS:
                findings.append(_finding(
                    "image_too_dark", "review", row, column,
                    f"{column}='{reference}' is very dark (average brightness "
                    f"{m['brightness']:.0f} of 255)",
                    "Check whether this image is usable", context,
                ))
            elif m["brightness"] > BRIGHT_BRIGHTNESS:
                findings.append(_finding(
                    "image_too_bright", "review", row, column,
                    f"{column}='{reference}' is very bright or washed out (average "
                    f"brightness {m['brightness']:.0f} of 255)",
                    "Check whether this image is usable", context,
                ))
            elif m["contrast"] < BLANK_CONTRAST:
                findings.append(_finding(
                    "image_blank", "review", row, column,
                    f"{column}='{reference}' is almost a single flat colour "
                    f"(brightness spread {m['contrast']:.1f})",
                    "Check whether this image has any content", context,
                ))

        return findings

    def _set_findings(self, column, measured, context) -> list[dict]:
        rows = list(measured)
        references = [measured[row][0] for row in rows]
        metrics = [measured[row][1] for row in rows]
        findings = []

        # Blur and size, compared with the rest of the set.
        for key, check, label in (
            ("sharpness", "image_blurry", "much blurrier"),
            ("pixels", "image_small_for_set", "much smaller"),
        ):
            values = np.array([
                m["width"] * m["height"] if key == "pixels" else m[key]
                for m in metrics
            ], dtype=float)
            typical = float(np.median(values))
            deviations = _robust_z(np.log(values + 1))

            for row, reference, value, deviation in zip(rows, references, values, deviations):
                if deviation >= -SET_Z_THRESHOLD or value > SET_MAX_RATIO * typical:
                    continue

                findings.append(_finding(
                    check, "review", row, column,
                    f"{column}='{reference}' is {label} than the other images "
                    f"({value:.0f} vs typical {typical:.0f}; {-deviation:.1f} typical "
                    "spreads below)",
                    "Check whether this image is good enough to keep", context,
                    score=round(float(-deviation), 2), score_type=f"{key}_deviation",
                ))

        # Near-duplicates: similar fingerprint AND near-identical layout.
        hashes = np.array([m["hash"] for m in metrics])
        layouts = np.array([m["layout"] for m in metrics])
        for index in range(1, len(rows)):
            distances = (hashes[:index] != hashes[index]).sum(axis=1)
            correlations = layouts[:index] @ layouts[index] / layouts.shape[1]
            matches = np.where(
                (distances <= DUPLICATE_MAX_BITS)
                & (correlations >= DUPLICATE_MIN_LAYOUT_CORRELATION)
            )[0]
            if len(matches) == 0:
                continue

            closest = int(matches[np.argmax(correlations[matches])])
            findings.append(_finding(
                "image_near_duplicate", "review", rows[index], column,
                f"{column}='{references[index]}' looks like a copy of "
                f"'{references[closest]}' (row {rows[closest]}): fingerprints differ "
                f"in {distances[closest]} of 64 bits and layouts correlate "
                f"{correlations[closest]:.3f}",
                f"Check whether this image duplicates row {rows[closest]}", context,
                score=round(float(correlations[closest]), 4), score_type="layout_correlation",
            ))

        # Images unlike the rest of the set.
        features = np.array([m["features"] for m in metrics])
        model = IsolationForest(n_estimators=N_ESTIMATORS, random_state=RANDOM_STATE)
        scores = -model.fit(features).score_samples(features)
        q1, q3 = np.percentile(scores, [25, 75])
        threshold = max(q3 + IMAGE_IQR_MULTIPLIER * (q3 - q1), MIN_ANOMALY_SCORE)

        for row, reference, m, score in zip(rows, references, metrics, scores):
            if score <= threshold:
                continue

            findings.append(_finding(
                "image_unusual_content", "review", row, column,
                f"{column}='{reference}' looks unlike the other images "
                f"({_main_difference(m, metrics)}; anomaly score {score:.3f}, "
                f"flag threshold {threshold:.3f})",
                "Check whether this image belongs in the dataset", context,
                score=round(float(score), 4), score_type="anomaly_score",
            ))

        return findings


def _main_difference(measurement, metrics) -> str:
    # A short, human explanation: which kind of feature differs most from
    # the set's typical image. A hint, not the model's internal reasoning.
    groups = {
        "colours differ": slice(0, 24),
        "brightness or contrast differ": slice(24, 26),
        "amount of detail differs": slice(26, 27),
        "shape differs": slice(27, 28),
        "layout differs": slice(28, 92),
    }
    features = np.array([m["features"] for m in metrics])
    median = np.median(features, axis=0)
    # The small constant keeps features that barely vary from dominating.
    spread = np.median(np.abs(features - median), axis=0) + 0.01

    distances = {
        label: float(np.mean(np.abs(measurement["features"][part] - median[part]) / spread[part]))
        for label, part in groups.items()
    }

    return max(distances, key=distances.get)


def _finding(check, status, row, field, message, action, context, score=None, score_type=None):
    if row in context.get("invalid_rows", set()):
        message += ". This row also failed the schema rule checks"

    return make_finding(
        check=check,
        status=status,
        message=message,
        method=ImageAnomalyValidator.name,
        row=row,
        field=field,
        score=score,
        score_type=score_type,
        recommended_action=action,
    )
