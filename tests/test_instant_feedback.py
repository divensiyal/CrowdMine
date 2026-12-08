import io
import tempfile
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from tests.image_fixtures import build_image_zip, jpeg_bytes, product_photo
from tests.test_ai_validation_api import _csv_bytes, _login, client
from tests.test_automatic_validation import _new_request, _upload
from tests.test_numeric_anomaly import PLANTED, SCHEMA, _customers


OWNER = ("instant_owner", "instant_owner@example.com")


def _precheck(headers, request_id, name, data, content_type="application/octet-stream"):
    return client.post(
        "/api/ai-validation/precheck",
        params={"request_id": request_id},
        files={"file": (name, data, content_type)},
        headers=headers,
    )


def test_typos_come_with_a_suggested_fix():
    owner = _login(*OWNER)
    request_id = _new_request(owner, [
        {"field_name": "gender", "data_type": "string", "allowed_values": ["Male", "Female", "Other"]},
        {"field_name": "age", "data_type": "integer"},
    ])

    rng = np.random.default_rng(5)
    rows = [{"gender": str(rng.choice(["Male", "Female"])), "age": str(int(rng.integers(20, 60)))} for _ in range(200)]
    _upload(owner, request_id, "people.csv", _csv_bytes(rows))

    result = client.post(
        "/api/ai-validation/check-records",
        json={"request_id": request_id, "records": [{"gender": "Femal", "age": "33"}]},
        headers=owner,
    ).json()

    suggestions = {f["check"]: f["suggestion"] for f in result["findings"]}

    assert suggestions["allowed_values"] == "Female"
    assert suggestions["category_typo"] == "Female"


def test_precheck_finds_problems_without_saving():
    owner = _login(*OWNER)
    request_id = _new_request(owner, [{k: v for k, v in SCHEMA[0].items() if v is not None}])
    before = len(client.get("/api/contributions/", headers=owner).json())

    response = _precheck(owner, request_id, "customers.csv", _csv_bytes(_customers(50) + PLANTED), "text/csv")

    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "needs_review"
    assert {51, 52, 53} <= {f["row"] for f in result["findings"]}
    assert result["findings_total"] >= 3
    assert len(client.get("/api/contributions/", headers=owner).json()) == before


def test_single_images_are_checked_against_earlier_images():
    owner = _login(*OWNER)
    request_id = _new_request(owner, [{"field_name": "image", "data_type": "image"}])

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "earlier.zip"
        build_image_zip(path, count=60, seed=7, inject=False, with_csv=False)
        upload = _upload(owner, request_id, "earlier.zip", path.read_bytes())
        assert upload["ai_validation"]["status"] in ("validated", "needs_review")

        with zipfile.ZipFile(path) as archive:
            earlier_photo = archive.read(sorted(archive.namelist())[3])

    blurred = Image.open(io.BytesIO(jpeg_bytes(product_photo(np.random.default_rng(1))))).filter(ImageFilter.GaussianBlur(8))
    blurred_result = _precheck(owner, request_id, "blurry.jpg", jpeg_bytes(blurred), "image/jpeg").json()
    copy_result = _precheck(owner, request_id, "copy.jpg", earlier_photo, "image/jpeg").json()

    assert "image_blurry" in {f["check"] for f in blurred_result["findings"]}
    assert all(f["row"] == 1 for f in blurred_result["findings"])
    assert "blurry.jpg" in blurred_result["findings"][0]["message"]
    assert "image_near_duplicate" in {f["check"] for f in copy_result["findings"]}
    assert copy_result["summary"]["reference_images"] >= 20


def test_broken_and_unsupported_files_are_reported():
    owner = _login(*OWNER)
    request_id = _new_request(owner, [])

    broken = _precheck(owner, request_id, "photo.jpg", b"not really an image", "image/jpeg").json()
    unsupported = _precheck(owner, request_id, "notes.docx", b"x")

    assert broken["status"] in ("invalid", "needs_review")
    assert broken["status"] == "invalid" or any(f["check"] == "image_unreadable" for f in broken["findings"])
    assert unsupported.status_code == 400


def test_a_single_image_can_be_uploaded():
    owner = _login(*OWNER)
    request_id = _new_request(owner, [{"field_name": "image", "data_type": "image"}])

    photo = jpeg_bytes(product_photo(np.random.default_rng(2)))
    upload = client.post(
        "/api/uploads/",
        params={"request_id": request_id},
        files={"file": ("mug.jpg", photo, "image/jpeg")},
        headers=owner,
    )

    assert upload.status_code == 200
    body = upload.json()
    assert body["file"]["original_filename"] == "mug.jpg"
    assert body["file"]["file_path"].endswith(".zip")
    assert body["validation"]["valid"] is True
    assert body["ai_validation"]["total_rows"] == 1


def test_contributor_can_confirm_unusual_values():
    owner = _login(*OWNER)
    stranger = _login("instant_stranger", "instant_stranger@example.com")
    request_id = _new_request(owner, [{k: v for k, v in SCHEMA[0].items() if v is not None}])

    upload = _upload(owner, request_id, "customers.csv", _csv_bytes(_customers(50) + PLANTED))
    contribution_id = upload["contribution_id"]
    url = f"/api/ai-validation/contributions/{contribution_id}/confirmations"

    # Row 52 has an income of 400000: unusual, but the contributor says it is right.
    body = {"confirmations": [{"row": 52, "field": "monthly_income"}]}
    assert client.post(url, json=body, headers=stranger).status_code == 403

    confirmed = client.post(url, json=body, headers=owner).json()
    assert confirmed["confirmed"] >= 1

    report = client.get(f"/api/ai-validation/contributions/{contribution_id}", headers=owner).json()["report"]
    row_52 = [f for f in report["findings"] if f["row"] == 52]
    assert any(f.get("confirmed_by_contributor") for f in row_52)
    # Rule failures cannot be confirmed away.
    assert not any(f.get("confirmed_by_contributor") for f in report["findings"] if f["status"] == "fail")
    assert report["summary"]["confirmed_findings"] == confirmed["confirmed"]
