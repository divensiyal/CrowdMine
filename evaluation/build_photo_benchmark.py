"""Builds a labelled photo set for tuning and testing the image subject check.

Run from the backend folder:

    python -m evaluation.build_photo_benchmark

Downloads up to PER_SUBJECT freely licensed photos per subject from
Wikimedia Commons into evaluation/photo_benchmark/ (not committed), with
labels.csv listing each file's subject, source and licence. Photos are
found by words in their file title ("Coffee mug on desk.jpg"), which is
much cleaner than a full-text search, though not perfect. Every subject
is split in half by a fixed rule: "tune" photos may be used to choose
settings, "test" photos only to report results.
"""

import csv
import hashlib
import io
import json
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import httpx
from PIL import Image

OUTPUT = Path(__file__).resolve().parent / "photo_benchmark"
PER_SUBJECT = 16
WIDTH = 400
# Wikimedia asks automated clients to say who they are and how to reach them.
USER_AGENT = "CrowdMineStudentProject/1.0 (https://github.com/divensiyal/CrowdMine; final-year project, photo benchmark)"
# Photos downloaded at the same time (kept small to be polite).
WORKERS = 2

# Subject -> title phrases to search for. Lookalike groups are included on
# purpose: they are the hard cases (a teapot sent to a mug request).
SUBJECTS = {
    # Kitchen things
    "mug": ["coffee mug", "tea mug", "ceramic mug", "mug"],
    "cup": ["teacup", "coffee cup", "cup and saucer"],
    "teapot": ["teapot"],
    "vase": ["vase"],
    "bowl": ["bowl"],
    "bottle": ["water bottle", "glass bottle"],
    "wine glass": ["wine glass"],
    "plate": ["dinner plate", "plate"],
    # Farm animals
    "cow": ["cow", "dairy cow", "cattle"],
    "water buffalo": ["water buffalo"],
    "horse": ["horse"],
    "goat": ["goat"],
    "sheep": ["sheep"],
    "pig": ["domestic pig", "pig"],
    "chicken": ["chicken hen", "rooster", "hen"],
    # Pets and wild animals
    "dog": ["dog"],
    "cat": ["domestic cat", "cat"],
    "elephant": ["elephant"],
    "monkey": ["macaque", "monkey"],
    "bird": ["sparrow", "bird"],
    # Vehicles
    "car": ["car", "sedan"],
    "truck": ["truck", "lorry"],
    "bus": ["bus"],
    "bicycle": ["bicycle"],
    "motorcycle": ["motorcycle"],
    "auto rickshaw": ["auto rickshaw"],
    # Electronics
    "laptop": ["laptop"],
    "mobile phone": ["smartphone", "mobile phone"],
    "computer keyboard": ["computer keyboard"],
    "television": ["television set"],
    # Clothing
    "shoe": ["shoe", "sneaker", "sneakers"],
    "backpack": ["backpack"],
    "umbrella": ["umbrella"],
    "hat": ["hat"],
    # Food and plants
    "banana": ["banana"],
    "mango": ["mango"],
    "apple": ["apple fruit", "apples"],
    "coconut": ["coconut"],
    "tomato": ["tomato"],
    "flower": ["flower"],
    "tree": ["tree"],
    # Furniture and places
    "chair": ["chair"],
    "sofa": ["sofa"],
    "pothole": ["pothole"],
    "building": ["building"],
}

# Pairs where either answer is defensible (a requester asking for mugs
# might accept a cup). Not scored either way.
RELATED = [("mug", "cup"), ("cow", "water buffalo"), ("car", "truck"), ("bowl", "plate")]


@lru_cache(maxsize=1)
def _client() -> httpx.Client:
    # One client reuses its connections: a new secure connection can take
    # seconds to set up, a reused one costs nothing.
    return httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=60, follow_redirects=True)


def _get(url: str) -> bytes:
    for attempt in range(3):
        try:
            response = _client().get(url)
            response.raise_for_status()
            return response.content
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))


def search(phrase: str, limit: int = 50) -> list[dict]:
    query = urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f'filetype:bitmap intitle:"{phrase}"', "gsrnamespace": 6, "gsrlimit": limit,
        "prop": "imageinfo", "iiprop": "url|mime|extmetadata", "iiurlwidth": WIDTH,
    })
    pages = json.loads(_get(f"https://commons.wikimedia.org/w/api.php?{query}")).get("query", {}).get("pages", {})
    found = []
    for page in sorted(pages.values(), key=lambda page: page.get("index", 0)):
        info = (page.get("imageinfo") or [{}])[0]
        if info.get("mime") != "image/jpeg" or "thumburl" not in info:
            continue
        found.append({
            "title": page["title"],
            "url": info["thumburl"],
            "source": info.get("descriptionurl", ""),
            "licence": info.get("extmetadata", {}).get("LicenseShortName", {}).get("value", ""),
        })
    return found


def _download(result: dict) -> bytes | None:
    try:
        data = _get(result["url"])
        image = Image.open(io.BytesIO(data))
        image.load()
        return data if min(image.size) >= 100 else None
    except Exception:
        return None


def main():
    OUTPUT.mkdir(exist_ok=True)
    labels_path = OUTPUT / "labels.csv"
    rows = []
    seen = set()
    pool = ThreadPoolExecutor(WORKERS)

    for subject, phrases in SUBJECTS.items():
        folder = OUTPUT / subject.replace(" ", "_")
        folder.mkdir(exist_ok=True)
        # Each finished subject is saved, so an interrupted run resumes.
        done = folder / "labels.json"
        if done.is_file():
            rows.extend(json.loads(done.read_text(encoding="utf-8")))
            print(f"{subject:16s} already downloaded", flush=True)
            continue
        kept = 0
        subject_rows = []

        for phrase in phrases:
            if kept >= PER_SUBJECT:
                break
            results = [result for result in search(phrase) if result["url"] not in seen]
            seen.update(result["url"] for result in results)
            # Download a few more than needed in parallel, keep them in order.
            candidates = results[:2 * (PER_SUBJECT - kept) + 4]
            for result, data in zip(candidates, pool.map(_download, candidates)):
                if kept >= PER_SUBJECT:
                    break
                if data is None:
                    continue

                kept += 1
                name = f"{folder.name}/{kept:02d}.jpg"
                (OUTPUT / name).write_bytes(data)
                # A fixed split by file contents: half to tune, half to test.
                split = "tune" if int(hashlib.md5(data).hexdigest(), 16) % 2 == 0 else "test"
                subject_rows.append({"file": name, "subject": subject, "split": split, **{
                    key: result[key] for key in ("title", "source", "licence")
                }})

        done.write_text(json.dumps(subject_rows), encoding="utf-8")
        rows.extend(subject_rows)
        print(f"{subject:16s} {kept} photos", flush=True)

    with labels_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["file", "subject", "split", "title", "source", "licence"])
        writer.writeheader()
        writer.writerows(rows)

    (OUTPUT / "related.json").write_text(json.dumps(RELATED), encoding="utf-8")
    print(f"{len(rows)} photos in {OUTPUT}")


if __name__ == "__main__":
    main()
