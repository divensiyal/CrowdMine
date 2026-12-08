import io
import tempfile
import zipfile
from pathlib import Path

import numpy as np

from tests.image_fixtures import build_image_zip, jpeg_bytes, product_photo
from tests.test_ai_validation_api import _login, client
from tests.test_automatic_validation import _new_request


OWNER = ("photo_records_owner", "photo_records_owner@example.com")
CONTRIBUTOR = ("photo_records_contributor", "photo_records_contributor@example.com")

SCHEMA = [
    {"field_name": "image", "data_type": "image", "is_required": True},
    {"field_name": "label", "data_type": "string", "is_required": True},
    {"field_name": "price", "data_type": "number", "is_required": True},
]


def _upload(headers, request_id, name, data, media_type):
    response = client.post(
        "/api/uploads/", params={"request_id": request_id},
        files={"file": (name, data, media_type)}, headers=headers,
    )
    assert response.status_code == 200
    return response.json()


def test_typed_details_are_compared_with_earlier_photo_details():
    owner = _login(*OWNER)
    contributor = _login(*CONTRIBUTOR)
    request_id = _new_request(owner, SCHEMA)

    # Earlier photos with a CSV of their label and price (200-900).
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "earlier.zip"
        build_image_zip(path, count=40, inject=False)
        _upload(contributor, request_id, "earlier.zip", path.read_bytes(), "application/zip")

    def check(price):
        return client.post("/api/ai-validation/check-records", headers=contributor, json={
            "request_id": request_id,
            "records": [{"image": "IMG_0001.jpg", "label": "mug", "price": str(price)}],
        }).json()

    usual = check(450)
    assert usual["reference_source"] == "request"
    assert usual["reference_rows"] == 40
    # The photo's file name is not judged as data.
    assert not any(finding["field"] == "image" for finding in usual["findings"])

    unusual = check(90000)
    assert any(finding["field"] == "price" for finding in unusual["findings"])


def test_records_with_photos_upload_as_one_zip():
    # The record form sends photos and details as one ZIP with a CSV,
    # named like photos/1_<file>.jpg.
    owner = _login(*OWNER)
    contributor = _login(*CONTRIBUTOR)
    request_id = _new_request(owner, SCHEMA)

    rng = np.random.default_rng(1)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("photos/1_IMG_0001.jpg", jpeg_bytes(product_photo(rng)))
        archive.writestr("photos/2_IMG 0002.jpg", jpeg_bytes(product_photo(rng)))
        archive.writestr("details.csv", "image,label,price\nphotos/1_IMG_0001.jpg,mug,450\nphotos/2_IMG 0002.jpg,mug,\n")

    upload = _upload(contributor, request_id, "entered-records.zip", buffer.getvalue(), "application/zip")
    findings = upload["ai_validation"]["top_findings"]

    assert upload["ai_validation"]["total_rows"] == 2
    # The empty price on the second row is caught; nothing is missing.
    assert any(f["check"] == "required" and f["row"] == 2 for f in findings)
    assert not any(f["check"] in ("column_present", "image_missing") for f in findings)
