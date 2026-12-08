"""
Large evaluation of CrowdMine's AI validators across data types.

Run from the backend folder:
    python -m evaluation.benchmark            held-out results (seeds 100-119)
    python -m evaluation.benchmark --dev      development runs (seeds 0-4)
    python -m evaluation.benchmark --retest   fresh held-out runs (seeds 200-219)

For every dataset, errors of known types are planted in 10% of the rows
of a random sample, the AI validators and a simple non-AI baseline are
run, and each is scored against the known labels. Development runs are
for spotting problems and tuning; only held-out runs are reported, and
they are saved to evaluation/benchmark_results.md and .json.

Public datasets come from scikit-learn and are downloaded once to
C:\\Users\\<you>\\scikit_learn_data.
"""

import io
import json
import string
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageEnhance, ImageFilter
from sklearn import datasets
from sklearn.metrics import f1_score, precision_score, recall_score

from app.services.ai_validation.framework import run_validation_on_table
from app.services.ai_validation.numeric_anomaly import NumericAnomalyValidator
from app.services.ai_validation.profiler import profile_table
from app.services.image_archive import load_image_table
from app.services.schema_validation import is_empty, parse_value
from evaluation.evaluate_ai_validation import generate_clean_rows
from tests.image_fixtures import jpeg_bytes, product_photo
from tests.test_categorical_anomaly import _customers as categorical_customers
from tests.test_format_datetime import _orders
from tests.test_text_anomaly import _reviews


OUTPUT_DIR = Path(__file__).parent

DEV_SEEDS = range(0, 5)
TEST_SEEDS = range(100, 120)
# Fresh held-out seeds, used after seeds 100-119 had been seen and the
# category-number check was improved on development runs.
RETEST_SEEDS = range(200, 220)
ERROR_SHARE = 0.10

_cache = {}


def _cached(key, loader):
    if key not in _cache:
        _cache[key] = loader()
    return _cache[key]


def fmt(value: float) -> str:
    return f"{value:.6g}"


# ---------------------------------------------------------------------------
# 1. Planting errors
# ---------------------------------------------------------------------------

def plant_errors(rows: list[dict], error_types: dict, rng) -> list[str]:
    # error_types maps a name to a function (rows, index, rng) -> bool that
    # changes rows[index] in place and returns False if it cannot apply.
    labels = ["clean"] * len(rows)
    order = list(rng.permutation(len(rows)))
    names = list(error_types)
    wanted = int(round(ERROR_SHARE * len(rows)))

    for slot in range(wanted):
        name = names[slot % len(names)]
        while order:
            index = int(order.pop())
            if error_types[name](rows, index, rng):
                labels[index] = name
                break

    return labels


def _numeric_columns(rows):
    profile = profile_table(pd.DataFrame(rows, dtype=str), [])
    return NumericAnomalyValidator().applicable_columns(profile)


def numeric_errors(columns):
    def change(transform):
        def inject(rows, index, rng):
            column = columns[int(rng.integers(len(columns)))]
            value, error = parse_value(rows[index][column], "number")
            if error or value == 0:
                return False
            rows[index][column] = fmt(transform(value, rows, column, rng))
            return True
        return inject

    def from_other_row(value, rows, column, rng):
        return float(rows[int(rng.integers(len(rows)))][column])

    return {
        "extra_zero": change(lambda v, *_: v * 10),
        "wrong_units": change(lambda v, *_: v / 1000),
        "value_from_other_row": change(from_other_row),
        "shifted_15_percent": change(lambda v, *_: v * 1.15),
    }


def categorical_errors(rows, categorical, numeric):
    table = pd.DataFrame(rows, dtype=str)

    # Pairs of strongly related category columns, and category -> number
    # links, learned from the clean sample before errors are planted.
    pairs = []
    for a in categorical:
        for b in categorical:
            if a != b and table[a].nunique() <= 50 and table[b].nunique() <= 50:
                pairs.append((a, b))

    links = []
    for c in categorical:
        for x in numeric:
            numbers = pd.to_numeric(table[x], errors="coerce")
            groups = numbers.groupby(table[c])
            if groups.ngroups < 2 or numbers.var() == 0:
                continue
            explained = groups.transform("mean").var() / numbers.var()
            if explained >= 0.3:
                links.append((c, x))

    def typo(rows, index, rng):
        column = categorical[int(rng.integers(len(categorical)))]
        value = rows[index][column]
        if len(value) < 4:
            return False
        position = int(rng.integers(1, len(value) - 1))
        if rng.random() < 0.5:
            changed = value[:position] + value[position + 1:]
        else:
            changed = value[:position - 1] + value[position] + value[position - 1] + value[position + 1:]
        if changed == value or changed in set(table[column]):
            return False
        rows[index][column] = changed
        return True

    def case_variant(rows, index, rng):
        column = categorical[int(rng.integers(len(categorical)))]
        value = rows[index][column]
        changed = value.lower() if value != value.lower() else value.upper()
        if changed == value or len(value) < 2:
            return False
        rows[index][column] = changed
        return True

    def impossible_combination(rows, index, rng):
        if not pairs:
            return False
        a, b = pairs[int(rng.integers(len(pairs)))]
        counts = table[a].value_counts()
        seen_with_b = set(table.loc[table[b] == rows[index][b], a])
        candidates = [v for v, n in counts.items() if n >= 0.05 * len(table) and v not in seen_with_b]
        if not candidates:
            return False
        rows[index][a] = candidates[int(rng.integers(len(candidates)))]
        return True

    def number_wrong_for_category(rows, index, rng):
        if not links:
            return False
        c, x = links[int(rng.integers(len(links)))]
        numbers = pd.to_numeric(table[x], errors="coerce")
        medians = numbers.groupby(table[c]).median()
        own = medians.get(rows[index][c])
        if own is None or pd.isna(own):
            return False
        other = (medians - own).abs().idxmax()
        rows[index][x] = fmt(float(medians[other]))
        return True

    errors = {
        "category_typo": typo,
        "category_case_variant": case_variant,
        "impossible_combination": impossible_combination,
        "number_wrong_for_category": number_wrong_for_category,
    }
    errors.update({f"numeric_{k}": v for k, v in numeric_errors(numeric).items() if k == "extra_zero"})
    return errors


MASH_LETTERS = "qwertyuiopasdfghjklzxcvbnm"


def text_errors(column, off_topic_pool):
    def off_topic(rows, index, rng):
        rows[index][column] = off_topic_pool[int(rng.integers(len(off_topic_pool)))]
        return True

    def keyboard_mash(rows, index, rng):
        words = ["".join(rng.choice(list(MASH_LETTERS), int(rng.integers(3, 9)))) for _ in range(int(rng.integers(6, 14)))]
        rows[index][column] = " ".join(words)
        return True

    def copied(rows, index, rng):
        source = int(rng.integers(index)) if index > 0 else None
        if source is None:
            return False
        rows[index][column] = rows[source][column]
        return True

    def truncated(rows, index, rng):
        words = rows[index][column].split()
        if len(words) < 8:
            return False
        rows[index][column] = " ".join(words[:2])
        return True

    def broken_encoding(rows, index, rng):
        text = rows[index][column]
        words = text.split()
        position = int(rng.integers(len(words)))
        words.insert(position, "itâ€™s")
        rows[index][column] = " ".join(words)
        return True

    return {
        "off_topic_text": off_topic,
        "keyboard_mash": keyboard_mash,
        "copied_text": copied,
        "truncated_text": truncated,
        "broken_encoding": broken_encoding,
    }


def order_errors():
    def set_value(column, make):
        def inject(rows, index, rng):
            rows[index][column] = make(rows, index, rng)
            return True
        return inject

    def duplicate_id(rows, index, rng):
        if index == 0:
            return False
        rows[index]["order_id"] = rows[int(rng.integers(index))]["order_id"]
        return True

    def wrong_order(rows, index, rng):
        signup = pd.Timestamp(rows[index]["signup_date"])
        rows[index]["last_purchase"] = str((signup - pd.Timedelta(days=int(rng.integers(30, 300)))).date())
        return True

    return {
        "id_wrong_format": set_value("order_id", lambda r, i, g: r[i]["order_id"].replace("-", "").lower()),
        "duplicate_id": duplicate_id,
        "phone_wrong_length": set_value("phone", lambda r, i, g: r[i]["phone"][:-2]),
        "phone_wrong_format": set_value("phone", lambda r, i, g: "+91 " + r[i]["phone"][:5] + " " + r[i]["phone"][5:]),
        "colour_wrong_format": set_value("colour", lambda r, i, g: str(g.choice(["red", "blue", "green", "black"]))),
        "placeholder_date": set_value("birth_date", lambda r, i, g: "1900-01-01"),
        "future_date": set_value("birth_date", lambda r, i, g: f"20{int(g.integers(31, 40))}-05-05"),
        "purchase_before_signup": wrong_order,
    }


# ---------------------------------------------------------------------------
# 2. Datasets
# ---------------------------------------------------------------------------

def _sample(frame: pd.DataFrame, size, rng) -> list[dict]:
    if size and len(frame) > size:
        frame = frame.iloc[rng.choice(len(frame), size, replace=False)]
    return [
        {column: ("" if pd.isna(value) else (fmt(value) if isinstance(value, float) else str(value)))
         for column, value in row.items()}
        for row in frame.to_dict(orient="records")
    ]


def numeric_dataset(loader, size=None):
    def build(rng):
        frame = loader()
        rows = _sample(frame, size, rng)
        return rows, plant_errors(rows, numeric_errors(_numeric_columns(rows)), rng)
    return build


def customers_numeric(rng):
    rows = generate_clean_rows(rng, 500)
    return rows, plant_errors(rows, numeric_errors(_numeric_columns(rows)), rng)


def adult(rng):
    frame = _cached("adult", lambda: datasets.fetch_openml("adult", version=2, as_frame=True, parser="auto").frame)
    rows = _sample(frame, 1000, rng)
    categorical = ["workclass", "education", "marital-status", "occupation", "relationship", "race", "sex", "native-country", "class"]
    numeric = ["age", "education-num", "hours-per-week"]
    return rows, plant_errors(rows, categorical_errors(rows, categorical, numeric), rng)


def customers_categorical(rng):
    rows = categorical_customers(600, seed=int(rng.integers(1_000_000)))
    for row in rows:
        del row["customer_id"]
    return rows, plant_errors(rows, categorical_errors(rows, ["country", "currency", "city", "gender"], ["income"]), rng)


def _newsgroups():
    def load():
        data = datasets.fetch_20newsgroups(subset="all", remove=("headers", "footers", "quotes"))
        posts = {}
        for text, target in zip(data.data, data.target):
            text = " ".join(text.split())
            if len(text) < 100:
                continue
            if len(text) > 600:
                text = text[:600].rsplit(" ", 1)[0]
            posts.setdefault(data.target_names[target], []).append(text)
        return posts
    return _cached("newsgroups", load)


OFF_TOPIC_GROUPS = ["rec.sport.hockey", "talk.politics.guns", "comp.windows.x", "misc.forsale", "soc.religion.christian"]


def newsgroup_posts(rng):
    posts = _newsgroups()
    main = posts["sci.space"]
    chosen = rng.choice(len(main), 400, replace=False)
    rows = [{"post_id": f"P{i + 1:04d}", "post": main[c]} for i, c in enumerate(chosen)]
    pool = [text for group in OFF_TOPIC_GROUPS for text in posts[group]]
    return rows, plant_errors(rows, text_errors("post", pool), rng)


def phone_reviews(rng):
    rows = _reviews(400, seed=int(rng.integers(1_000_000)))
    pool = [text for group in OFF_TOPIC_GROUPS for text in _newsgroups()[group]]
    return rows, plant_errors(rows, text_errors("review", pool), rng)


def orders(rng):
    rows = _orders(400, seed=int(rng.integers(1_000_000)))
    return rows, plant_errors(rows, order_errors(), rng)


# --- Images -------------------------------------------------------------------

def _png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _digit_images():
    digits = datasets.load_digits()
    return [
        Image.fromarray((image / 16 * 255).astype(np.uint8)).resize((64, 64), Image.Resampling.BILINEAR)
        for image in digits.images
    ]


def _face_images():
    faces = datasets.fetch_olivetti_faces()
    return [
        Image.fromarray((image * 255).astype(np.uint8)).resize((128, 128), Image.Resampling.BILINEAR)
        for image in faces.images
    ]


def image_dataset(own, foreign, size):
    # own/foreign: functions returning lists of PIL images, or the string
    # "products" for generated product photos.
    def build(rng):
        if own == "products":
            images = [product_photo(rng) for _ in range(size)]
            encode = jpeg_bytes
        else:
            pool = _cached(own.__name__, own)
            images = [pool[i] for i in rng.choice(len(pool), size, replace=False)]
            encode = _png
        foreign_pool = _cached(foreign.__name__, foreign)

        files = [encode(image) for image in images]
        rows = [{"image": f"img_{i + 1:04d}.{'jpg' if own == 'products' else 'png'}", "label": "item"} for i in range(size)]

        def replace(transform):
            def inject(rows, index, rng):
                files[index] = transform(images[index], index, rng)
                return True
            return inject

        def copy_of_earlier(image, index, rng):
            if index == 0:
                return None
            source = images[int(rng.integers(index))]
            width, height = source.size
            copy = source.resize((int(width * 1.25), int(height * 1.25)))
            return encode(ImageEnhance.Brightness(copy).enhance(1.1))

        def copied(rows, index, rng):
            data = copy_of_earlier(images[index], index, rng)
            if data is None:
                return False
            files[index] = data
            return True

        errors = {
            "blurred": replace(lambda im, i, g: encode(im.filter(ImageFilter.GaussianBlur(max(im.size) / 40)))),
            "darkened": replace(lambda im, i, g: encode(ImageEnhance.Brightness(im).enhance(0.05))),
            "shrunk": replace(lambda im, i, g: encode(im.resize((12, 12)))),
            "corrupted": replace(lambda im, i, g: b"not an image " + encode(im)[:50]),
            "copied_image": copied,
            "foreign_image": replace(lambda im, i, g: encode(
                foreign_pool[int(g.integers(len(foreign_pool)))].convert(im.mode).resize(im.size)
            )),
        }
        labels = plant_errors(rows, errors, rng)

        # Images listed in the CSV but missing from the ZIP.
        missing = max(1, size // 100)
        for i in range(missing):
            rows.append({"image": f"missing_{i}.png", "label": "item"})
            labels.append("missing_image")

        archive = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
        archive.close()
        with zipfile.ZipFile(archive.name, "w") as zipped:
            for row, data in zip(rows, files):
                zipped.writestr(row["image"], data)
            zipped.writestr("details.csv", pd.DataFrame(rows).to_csv(index=False))

        return archive.name, labels
    return build


def _product_photos_as_foreign():
    rng = np.random.default_rng(999)
    return [product_photo(rng, size=(128, 128)).convert("L") for _ in range(50)]


# ---------------------------------------------------------------------------
# 3. Baselines (simple, non-AI) and scoring
# ---------------------------------------------------------------------------

def _iqr_outliers(values: np.ndarray, multiplier=1.5) -> np.ndarray:
    known = ~np.isnan(values)
    if known.sum() < 4:
        return np.zeros(len(values), dtype=bool)
    q1, q3 = np.percentile(values[known], [25, 75])
    low, high = q1 - multiplier * (q3 - q1), q3 + multiplier * (q3 - q1)
    return known & ((values < low) | (values > high))


def _numbers(series) -> np.ndarray:
    return np.array([
        parse_value(v, "number")[0] if not is_empty(v) and parse_value(v, "number")[1] is None else np.nan
        for v in series
    ], dtype=float)


def baseline_numeric(table):
    flagged = set()
    for column in NumericAnomalyValidator().applicable_columns(profile_table(table, [])):
        flagged |= {i + 1 for i in np.where(_iqr_outliers(_numbers(table[column])))[0]}
    return flagged


def baseline_categorical(table):
    # Values used by at most 1% of rows, plus numeric box-plot outliers.
    flagged = baseline_numeric(table)
    profile = profile_table(table, [])
    for column in [c["column"] for c in profile["columns"] if c["modality"] in ("categorical", "boolean")]:
        counts = table[column].value_counts()
        rare = {value for value, count in counts.items() if count <= max(1, 0.01 * len(table))}
        flagged |= {i + 1 for i, value in enumerate(table[column]) if value in rare}
    return flagged


def baseline_text(table):
    # Length box-plot outliers plus exact duplicates.
    profile = profile_table(table, [])
    flagged = set()
    for column in [c["column"] for c in profile["columns"] if c["modality"] == "text"]:
        lengths = np.log(table[column].str.len().astype(float) + 1).to_numpy()
        flagged |= {i + 1 for i in np.where(_iqr_outliers(lengths))[0]}
        flagged |= {i + 1 for i in np.where(table[column].duplicated())[0]}
    return flagged


def baseline_orders(table):
    # Exact duplicate IDs plus box-plot outliers on dates.
    flagged = {i + 1 for i in np.where(table["order_id"].duplicated(keep=False))[0]}
    for column in ("birth_date", "signup_date", "last_purchase"):
        stamps = pd.to_datetime(table[column], errors="coerce")
        values = ((stamps - pd.Timestamp("1970-01-01")).dt.days).to_numpy(dtype=float)
        flagged |= {i + 1 for i in np.where(_iqr_outliers(values))[0]}
    return flagged


def baseline_images(report):
    # A plain upload check: only unreadable or missing files.
    return {
        f["row"] for f in report["findings"]
        if f["check"] in ("image_unreadable", "image_missing")
    }


def ai_rows(report):
    return {
        f["row"] for f in report["findings"]
        if f["method"] != "schema_rules" and f["status"] in ("fail", "review") and f["row"] is not None
    }


def score(labels, flagged):
    truth = [label != "clean" for label in labels]
    predicted = [(i + 1) in flagged for i in range(len(labels))]
    clean = truth.count(False)

    return {
        "precision": precision_score(truth, predicted, zero_division=0),
        "recall": recall_score(truth, predicted, zero_division=0),
        "f1": f1_score(truth, predicted, zero_division=0),
        "false_alarms_per_100_clean": 100 * sum(p and not t for t, p in zip(truth, predicted)) / clean,
        "detected": {
            kind: float(np.mean([(i + 1) in flagged for i, label in enumerate(labels) if label == kind]))
            for kind in sorted(set(labels) - {"clean"})
        },
    }


# ---------------------------------------------------------------------------
# 4. Running everything
# ---------------------------------------------------------------------------

DATASETS = [
    # name, data type, source, builder, baseline name, baseline
    ("Wine", "numeric", "real", numeric_dataset(lambda: datasets.load_wine(as_frame=True).data), "box-plot rule per column", baseline_numeric),
    ("Breast cancer", "numeric", "real", numeric_dataset(lambda: datasets.load_breast_cancer(as_frame=True).data), "box-plot rule per column", baseline_numeric),
    ("Diabetes", "numeric", "real", numeric_dataset(lambda: datasets.load_diabetes(as_frame=True, scaled=False).data), "box-plot rule per column", baseline_numeric),
    ("California housing", "numeric", "real", numeric_dataset(lambda: _cached("california", lambda: datasets.fetch_california_housing(as_frame=True).data), 1000), "box-plot rule per column", baseline_numeric),
    ("Customers", "numeric", "generated", customers_numeric, "box-plot rule per column", baseline_numeric),
    ("Adult census", "categorical + numeric", "real", adult, "rare values + box-plot rule", baseline_categorical),
    ("Customers by country", "categorical + numeric", "generated", customers_categorical, "rare values + box-plot rule", baseline_categorical),
    ("20 Newsgroups (sci.space)", "text", "real", newsgroup_posts, "length outliers + exact duplicates", baseline_text),
    ("Phone reviews", "text", "generated", phone_reviews, "length outliers + exact duplicates", baseline_text),
    ("Orders", "IDs, codes, dates", "generated", orders, "duplicate IDs + date box-plot rule", baseline_orders),
    ("Handwritten digits", "images", "real", image_dataset(_digit_images, _face_images, 300), "file integrity only", None),
    ("Olivetti faces", "images", "real", image_dataset(_face_images, _digit_images, 300), "file integrity only", None),
    ("Product photos", "images", "generated", image_dataset("products", _face_images, 150), "file integrity only", None),
]


def run_dataset(builder, baseline, seed):
    rng = np.random.default_rng(seed)
    built, labels = builder(rng)

    if isinstance(built, str):
        table, _ = load_image_table(built)
        report = run_validation_on_table(table, [], image_archive=built)
        Path(built).unlink()
        baseline_flags = baseline_images(report)
    else:
        table = pd.DataFrame(built, dtype=str)
        report = run_validation_on_table(table, [])
        baseline_flags = baseline(table)

    errors = [a for a in report["strategies"]["applied"] if a.get("status") == "error"]
    if errors:
        raise RuntimeError(f"validator crashed: {errors}")

    return score(labels, ai_rows(report)), score(labels, baseline_flags)


def evaluate(seeds):
    results = []

    for name, kind, source, builder, baseline_name, baseline in DATASETS:
        started = time.time()
        ai_runs, baseline_runs = zip(*(run_dataset(builder, baseline, seed) for seed in seeds))
        results.append({
            "dataset": name, "data_type": kind, "source": source,
            "baseline": baseline_name, "runs": len(seeds),
            "ai": list(ai_runs), "baseline_runs": list(baseline_runs),
        })
        print(f"  {name:28s} done in {time.time() - started:.0f}s", file=sys.stderr)

    return results


def _mean(runs, key):
    return float(np.mean([run[key] for run in runs]))


def _sd(runs, key):
    return float(np.std([run[key] for run in runs]))


def build_report(results, seeds, title) -> str:
    lines = [
        f"# {title}",
        "",
        f"Each dataset: a random sample with errors planted in {ERROR_SHARE:.0%} of rows "
        f"(evenly across its error types), averaged over {len(seeds)} runs "
        f"(seeds {seeds.start}-{seeds.stop - 1}). No schema rules are used, so this "
        "measures the AI validators alone. A row counts as flagged by the AI when any "
        "AI validator gives it a `review` or `fail`.",
        "",
        "## Overall",
        "",
        "| Dataset | Data type | Source | AI precision | AI recall | AI F1 | AI false alarms per 100 clean rows | Baseline | Baseline F1 | Baseline false alarms per 100 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]

    for r in results:
        ai, base = r["ai"], r["baseline_runs"]
        lines.append(
            f"| {r['dataset']} | {r['data_type']} | {r['source']} "
            f"| {_mean(ai, 'precision'):.2f} | {_mean(ai, 'recall'):.2f} "
            f"| {_mean(ai, 'f1'):.2f} ± {_sd(ai, 'f1'):.2f} "
            f"| {_mean(ai, 'false_alarms_per_100_clean'):.1f} "
            f"| {r['baseline']} | {_mean(base, 'f1'):.2f} ± {_sd(base, 'f1'):.2f} "
            f"| {_mean(base, 'false_alarms_per_100_clean'):.1f} |"
        )

    lines += ["", "## Detection rate by error type", ""]

    for r in results:
        kinds = r["ai"][0]["detected"]
        lines += [
            f"**{r['dataset']}**",
            "",
            "| Error type | AI | Baseline |",
            "|---|---|---|",
        ]
        for kind in kinds:
            ai_rate = np.mean([run["detected"][kind] for run in r["ai"]])
            base_rate = np.mean([run["detected"][kind] for run in r["baseline_runs"]])
            lines.append(f"| {kind} | {ai_rate:.0%} | {base_rate:.0%} |")
        lines.append("")

    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    development = "--dev" in sys.argv
    retest = "--retest" in sys.argv
    seeds = DEV_SEEDS if development else RETEST_SEEDS if retest else TEST_SEEDS

    # --seeds 300 runs 20 fresh held-out seeds starting at 300, used after
    # a change to the validators (results saved with that suffix).
    if "--seeds" in sys.argv:
        start = int(sys.argv[sys.argv.index("--seeds") + 1])
        seeds = range(start, start + 20)
    title = "CrowdMine AI validation benchmark (" + (
        "development runs" if development
        else "fresh held-out runs" if retest
        else "held-out runs"
    ) + ")"
    suffix = "_retest" if retest else ""
    if "--seeds" in sys.argv:
        suffix = f"_seeds{seeds.start}"
        title = f"CrowdMine AI validation benchmark (fresh held-out runs, seeds {seeds.start}-{seeds.stop - 1})"

    results = evaluate(seeds)
    report = build_report(results, seeds, title)

    if development:
        (OUTPUT_DIR / "benchmark_dev.md").write_text(report, encoding="utf-8")
    else:
        (OUTPUT_DIR / f"benchmark_results{suffix}.md").write_text(report, encoding="utf-8")
        (OUTPUT_DIR / f"benchmark_results{suffix}.json").write_text(json.dumps(results, indent=1), encoding="utf-8")

    print(report)
