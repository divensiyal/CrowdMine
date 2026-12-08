import tempfile
import zipfile
from pathlib import Path

import pandas as pd

from app.services.ai_validation.framework import run_validation, run_validation_on_table
from app.services.data_validation import validate_file
from app.services.image_archive import load_image_table
from tests.image_fixtures import build_image_zip
from tests.test_ai_validation_api import _login, client


def _image_findings(report):
    flagged = {}
    for finding in report["findings"]:
        if finding["method"] == "image_anomaly":
            flagged.setdefault(finding["row"], []).append(finding)
    return flagged


def test_upload_check_accepts_image_zip_and_rejects_bad_ones():
    with tempfile.TemporaryDirectory() as folder:
        good = Path(folder) / "good.zip"
        build_image_zip(good, count=5, inject=False)

        no_images = Path(folder) / "empty.zip"
        with zipfile.ZipFile(no_images, "w") as archive:
            archive.writestr("readme.txt", "nothing here")

        unsafe = Path(folder) / "unsafe.zip"
        with zipfile.ZipFile(unsafe, "w") as archive:
            archive.writestr("../escape.jpg", b"x")

        not_zip = Path(folder) / "fake.zip"
        not_zip.write_bytes(b"not a zip at all")

        assert validate_file(str(good)) == {"valid": True, "errors": []}
        assert validate_file(str(no_images))["errors"] == ["ZIP contains no image files"]
        assert "unsafe file paths" in validate_file(str(unsafe))["errors"][0]
        assert validate_file(str(not_zip))["valid"] is False


def test_zip_csv_is_joined_to_images():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "images.zip"
        build_image_zip(path, count=5, inject=False)
        with zipfile.ZipFile(path, "a") as archive:
            archive.writestr("photos/extra.png", b"")

        table, column = load_image_table(str(path))

    assert column == "image"
    assert list(table.columns) == ["image", "label", "price"]
    # 5 rows from the CSV plus the image the CSV does not mention.
    assert len(table) == 6
    assert table.iloc[-1]["image"] == "photos/extra.png"


def test_planted_image_problems_are_found():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "images.zip"
        planted = build_image_zip(path)
        report = run_validation(str(path), [])

    flagged = _image_findings(report)

    for row, check in planted.items():
        assert check in {finding["check"] for finding in flagged.get(row, [])}, (row, check)

    statuses = {f["check"]: f["status"] for findings in flagged.values() for f in findings}
    assert statuses["image_unreadable"] == "fail"
    assert statuses["image_missing"] == "fail"
    assert statuses["image_blurry"] == "review"

    duplicate = next(f for f in flagged[30] if f["check"] == "image_near_duplicate")
    assert "row 3" in duplicate["message"]


def test_clean_image_set_has_few_findings():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "images.zip"
        build_image_zip(path, seed=21, inject=False)
        report = run_validation(str(path), [])

    assert len(_image_findings(report)) <= 2


def test_image_names_without_images_are_not_content_checked():
    table = pd.DataFrame({"photo": [f"img_{i}.jpg" for i in range(30)]})

    report = run_validation_on_table(table, [])
    reasons = {item["validator"]: item["reason"] for item in report["strategies"]["not_applied"]}

    assert "were not uploaded" in reasons["image_anomaly"]


def test_image_zip_through_the_api():
    headers = _login("ai_validation_owner", "ai_validation_owner@example.com")
    request_id = client.post(
        "/api/requests/",
        json={"title": "Product photo test", "target_records": 60},
        headers=headers,
    ).json()["request_id"]

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "photos.zip"
        build_image_zip(path)
        upload = client.post(
            "/api/uploads/",
            params={"request_id": request_id},
            files={"file": ("photos.zip", path.read_bytes(), "application/zip")},
            headers=headers,
        )

    assert upload.status_code == 200
    assert upload.json()["validation"]["valid"] is True

    response = client.post(
        "/api/ai-validation/",
        params={"request_id": request_id, "file_path": upload.json()["file"]["file_path"]},
        headers=headers,
    )

    assert response.status_code == 200
    applied = {item["validator"] for item in response.json()["strategies"]["applied"]}
    assert "image_anomaly" in applied
    assert 5 in _image_findings(response.json())
