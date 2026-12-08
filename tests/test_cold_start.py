import uuid

import numpy as np
from PIL import ImageFilter

from tests.image_fixtures import jpeg_bytes, product_photo
from tests.test_ai_validation_api import _csv_bytes, _login, client
from tests.test_automatic_validation import _new_request, _upload
from tests.test_instant_feedback import _precheck


OWNER = ("cold_start_owner", "cold_start_owner@example.com")


def _check(headers, request_id, records):
    response = client.post(
        "/api/ai-validation/check-records",
        json={"request_id": request_id, "records": records},
        headers=headers,
    )
    assert response.status_code == 200
    return response.json()


def test_first_record_ever_gets_an_ai_review():
    owner = _login(*OWNER)
    tag = uuid.uuid4().hex[:6]
    request_id = _new_request(owner, [
        {"field_name": f"applicant_age_{tag}", "data_type": "integer"},
        {"field_name": f"cover_note_{tag}", "data_type": "text"},
        {"field_name": f"contact_email_{tag}", "data_type": "string"},
        {"field_name": f"mobile_{tag}", "data_type": "string"},
    ])

    bad = _check(owner, request_id, [{
        f"applicant_age_{tag}": "250",
        f"cover_note_{tag}": "asdkjh qwzx lkjhgf poiuyt",
        f"contact_email_{tag}": "venka@gmail",
        f"mobile_{tag}": "98765",
    }])

    checks = {finding["check"] for finding in bad["findings"]}
    assert bad["reference_source"] == "none"
    assert "built-in knowledge" in bad["note"]
    assert {"implausible_value", "text_unlikely_english", "invalid_email", "invalid_phone"} <= checks
    assert all(f["method"] == "knowledge_priors" for f in bad["findings"])
    assert bad["records"][0]["status"] == "review"

    good = _check(owner, request_id, [{
        f"applicant_age_{tag}": "34",
        f"cover_note_{tag}": "I have five years of experience in customer research.",
        f"contact_email_{tag}": "asha.rao@example.com",
        f"mobile_{tag}": "+91 98765 43210",
    }])
    assert good["findings"] == []
    assert good["records"][0]["status"] == "ok"


def test_new_request_learns_from_similar_requests():
    owner = _login(*OWNER)
    tag = uuid.uuid4().hex[:6]
    city, income = f"city_{tag}", f"income_{tag}"
    schema = [
        {"field_name": city, "data_type": "string"},
        {"field_name": income, "data_type": "integer"},
    ]

    rng = np.random.default_rng(3)
    earlier = _new_request(owner, schema)
    _upload(owner, earlier, "earlier.csv", _csv_bytes([
        {city: str(rng.choice(["Bengaluru", "Mumbai", "Chennai"])), income: str(int(rng.normal(60000, 8000)))}
        for _ in range(200)
    ]))

    fresh = _new_request(owner, schema)
    result = _check(owner, fresh, [{city: "Bengaluruu", income: "61000"}])

    assert result["reference_source"] == "similar_requests"
    assert "other requests" in result["note"]
    typo = next(f for f in result["findings"] if f["check"] == "category_typo")
    assert typo["suggestion"] == "Bengaluru"

    # A small file submitted to the fresh request is compared the same way.
    small = _upload(owner, fresh, "two.csv", _csv_bytes([
        {city: "Mumbai", income: "59000"},
        {city: "Bengaluruu", income: "60500"},
    ]))["ai_validation"]
    assert small["reference_source"] == "similar_requests"
    assert small["status"] == "needs_review"


def test_single_blurred_image_without_earlier_images():
    owner = _login(*OWNER)
    request_id = _new_request(owner, [])

    blurred = product_photo(np.random.default_rng(4)).filter(ImageFilter.GaussianBlur(9))
    sharp = product_photo(np.random.default_rng(5))

    blurred_result = _precheck(owner, request_id, "blurred.jpg", jpeg_bytes(blurred), "image/jpeg").json()
    sharp_result = _precheck(owner, request_id, "sharp.jpg", jpeg_bytes(sharp), "image/jpeg").json()

    assert "image_blurry" in {f["check"] for f in blurred_result["findings"]}
    assert sharp_result["findings"] == []
