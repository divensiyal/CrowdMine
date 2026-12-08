"""Creates the cow photo demo request, like the mug one but with real photos.

Run from the backend folder (after `python -m evaluation.setup_demo`, which
creates the demo accounts, and `python -m evaluation.download_clip`):

    python -m evaluation.setup_cow_demo

1. Creates (or reuses) the published request "Cow photo collection (AI
   validation demo)" owned by the demo account: an image, its breed and
   weight.
2. Downloads freely licensed cow photos from Wikimedia Commons, keeps the
   ones CLIP agrees show a cow, and uploads them as the demo contributor in
   one ZIP with a CSV of breeds and typical weights. The request then has
   earlier images to compare new uploads with.
3. Saves a few photos to try uploading yourself in evaluation/try_photos/
   (a new cow, and a horse, dog and goat that should be flagged).

Photos are downloaded each time and never committed; their sources and
licences are listed in evaluation/cow_photo_sources.md.
"""

import csv
import io
import json
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

from app.services.ai_validation.image_subject import model_available, subject_findings
from evaluation.setup_demo import (
    CONTRIBUTOR_EMAIL,
    CONTRIBUTOR_USERNAME,
    DEMO_EMAIL,
    DEMO_PASSWORD,
    _client_and_headers,
    get_or_create_request,
)

EVALUATION_DIR = Path(__file__).resolve().parent
TRY_DIR = EVALUATION_DIR / "try_photos"
SOURCES_FILE = EVALUATION_DIR / "cow_photo_sources.md"

COW_REQUEST = {
    "title": "Cow photo collection (AI validation demo)",
    "description": "Photos of cows with their breed and weight, uploaded as a ZIP",
    "target_records": 60,
    "category": "Computer Vision",
}

BREEDS = ["Holstein", "Jersey", "Gir", "Sahiwal", "Hereford", "Angus", "Other"]

COW_SCHEMA = [
    {"field_name": "image", "data_type": "image", "is_required": True,
     "description": "A clear photo of one cow"},
    {"field_name": "breed", "data_type": "string", "is_required": True, "allowed_values": BREEDS},
    {"field_name": "weight_kg", "data_type": "number", "is_required": True,
     "min_value": 0, "max_value": 1500},
]

# Search words per breed, and a typical adult weight (kg) and spread.
SEARCHES = {
    "Holstein": ("Holstein cow", 680, 60),
    "Jersey": ("Jersey cow", 450, 40),
    "Gir": ("Gir cattle", 385, 35),
    "Sahiwal": ("Sahiwal cattle", 400, 35),
    "Hereford": ("Hereford cattle", 600, 55),
    "Angus": ("Angus cattle", 550, 50),
}
PHOTOS_PER_BREED = 6

# To try by hand: one more cow, and things that are not cows. Each photo
# is checked to really show what its name says.
TRY_SEARCHES = {
    "another_cow": ("cow grazing", "cow"),
    "horse": ("horse in field", "horse"),
    "dog": ("dog portrait", "dog"),
    "goat": ("domestic goat", "goat"),
}

USER_AGENT = "CrowdMine-student-project/1.0 (demo data setup)"
WIDTH = 640


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def search_commons(words: str, limit: int) -> list[dict]:
    # Photo files on Wikimedia Commons matching the words, with a resized
    # copy's URL and the licence.
    query = urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f"filetype:bitmap {words}", "gsrnamespace": 6, "gsrlimit": limit,
        "prop": "imageinfo", "iiprop": "url|mime|extmetadata", "iiurlwidth": WIDTH,
    })
    pages = json.loads(_get(f"https://commons.wikimedia.org/w/api.php?{query}")).get("query", {}).get("pages", {})
    results = []

    for page in sorted(pages.values(), key=lambda page: page.get("index", 0)):
        info = (page.get("imageinfo") or [{}])[0]
        if info.get("mime") != "image/jpeg" or "thumburl" not in info:
            continue
        licence = info.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "see source")
        results.append({"title": page["title"], "url": info["thumburl"],
                        "source": info.get("descriptionurl", ""), "licence": licence})
    return results


def download_photos(words: str, wanted: int, subject: str | None) -> list[dict]:
    # Downloads up to `wanted` photos; with a subject, only photos CLIP
    # agrees show it are kept (search results are not always right).
    photos = []
    for result in search_commons(words, wanted * 3):
        if len(photos) >= wanted:
            break
        try:
            data = _get(result["url"])
            Image.open(io.BytesIO(data)).verify()
        except Exception:
            continue

        if subject:
            findings, _ = subject_findings([(1, "image", result["title"], data)], [subject])
            if findings:
                continue

        photos.append({**result, "data": data})
    return photos


def build_zip(photos: list[dict]) -> bytes:
    buffer = io.BytesIO()
    table = io.StringIO()
    writer = csv.writer(table)
    writer.writerow(["image", "breed", "weight_kg"])

    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for number, photo in enumerate(photos, start=1):
            name = f"cows/cow_{number:03d}.jpg"
            archive.writestr(name, photo["data"])
            writer.writerow([name, photo["breed"], photo["weight_kg"]])
        archive.writestr("details.csv", table.getvalue())

    return buffer.getvalue()


def main():
    if not model_available():
        raise SystemExit("Download the CLIP model first: python -m evaluation.download_clip")

    request_id = get_or_create_request(COW_REQUEST, COW_SCHEMA)
    client, contributor = _client_and_headers(CONTRIBUTOR_USERNAME, CONTRIBUTOR_EMAIL)

    existing = client.get("/api/contributions/", headers=contributor).json()
    already = [c for c in existing if c["request_id"] == request_id and c["file_name"] == "cow_photos.zip"]

    rng = np.random.default_rng(7)
    photos = []
    if already:
        print(f"Request {request_id} already has the starter photos (contribution {already[0]['id']})")
    else:
        for breed, (words, mean, spread) in SEARCHES.items():
            found = download_photos(words, PHOTOS_PER_BREED, "cow")
            for photo in found:
                photo["breed"] = breed
                photo["weight_kg"] = int(rng.normal(mean, spread))
            photos.extend(found)
            print(f"  {breed}: {len(found)} cow photos")

        upload = client.post(
            "/api/uploads/", params={"request_id": request_id},
            files={"file": ("cow_photos.zip", build_zip(photos), "application/zip")},
            headers=contributor,
        )
        upload.raise_for_status()
        result = upload.json()
        ai = result.get("ai_validation", {})
        print(f"Uploaded {len(photos)} cow photos as contribution {result.get('contribution_id')}: "
              f"{ai.get('status')}, {ai.get('flagged_rows')} flagged")

    TRY_DIR.mkdir(exist_ok=True)
    tried = []
    for name, (words, subject) in TRY_SEARCHES.items():
        found = download_photos(words, 1, subject)
        if found:
            (TRY_DIR / f"{name}.jpg").write_bytes(found[0]["data"])
            tried.append({**found[0], "file": f"try_photos/{name}.jpg"})

    lines = [
        "# Cow demo photo sources",
        "",
        "Downloaded from Wikimedia Commons by `evaluation/setup_cow_demo.py` for a local demo only; "
        "not committed. Each photo keeps its own licence.",
        "",
        "| Used as | File on Commons | Licence |",
        "|---|---|---|",
    ]
    for number, photo in enumerate(photos, start=1):
        lines.append(f"| cows/cow_{number:03d}.jpg ({photo['breed']}) | [{photo['title']}]({photo['source']}) | {photo['licence']} |")
    for photo in tried:
        lines.append(f"| {photo['file']} | [{photo['title']}]({photo['source']}) | {photo['licence']} |")
    if photos or tried:
        SOURCES_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print()
    print(f"Cow request: request_id {request_id} (owner {DEMO_EMAIL} / {DEMO_PASSWORD})")
    print(f"Try uploading these as the contributor: {', '.join(p['file'] for p in tried)}")


if __name__ == "__main__":
    main()
