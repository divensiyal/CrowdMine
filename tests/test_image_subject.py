import io

from PIL import Image
from sklearn.datasets import load_sample_image

from app.services.ai_validation.image_subject import model_available, subject_findings, subjects_from_request
from tests.test_ai_validation_api import _login, client


OWNER = ("subject_owner", "subject_owner@example.com")
CONTRIBUTOR = ("subject_contributor", "subject_contributor@example.com")


def _photo(name: str) -> bytes:
    # Real photos that ship with scikit-learn: a flower and a temple.
    buffer = io.BytesIO()
    Image.fromarray(load_sample_image(name)).save(buffer, "JPEG")
    return buffer.getvalue()


def test_subject_is_read_from_the_request():
    assert subjects_from_request("Product photo collection", "Photos of mugs with their price") == ["mug"]
    assert subjects_from_request("Pets", "Images of cats and dogs, one per photo") == ["cat", "dog"]
    assert subjects_from_request("Roads", "Clear pictures of potholes taken in Bengaluru.") == ["pothole"]
    assert subjects_from_request("Fruit", "", ["A clear photo of the banana"]) == ["banana"]
    assert subjects_from_request("Leaves", "", ["Tomato leaf"]) == ["tomato leaf"]
    assert subjects_from_request("Cows", "Photos of cows", ["A clear photo of one cow"]) == ["cow"]
    # Nothing to go on: the check is skipped rather than guessing.
    assert subjects_from_request("Product photo collection", "Upload images for our catalogue", ["image"]) == []


def test_images_of_something_else_are_flagged():
    if not model_available():
        print("skipped: CLIP model not downloaded")
        return

    images = [(1, "image", "flower.jpg", _photo("flower.jpg")), (2, "image", "china.jpg", _photo("china.jpg"))]

    findings, checked = subject_findings(images, ["flower"])
    assert checked == {1, 2}
    assert [finding["row"] for finding in findings] == [2]
    assert findings[0]["check"] == "image_wrong_subject"
    assert "does not look like a flower" in findings[0]["message"]

    findings, _ = subject_findings(images, ["building"])
    assert [finding["row"] for finding in findings] == [1]


def test_upload_reports_the_wrong_subject():
    if not model_available():
        print("skipped: CLIP model not downloaded")
        return

    owner = _login(*OWNER)
    contributor = _login(*CONTRIBUTOR)
    request_id = client.post(
        "/api/requests/",
        json={"title": "Garden flowers", "description": "Photos of flowers from home gardens", "target_records": 50},
        headers=owner,
    ).json()["request_id"]
    client.post(f"/api/requests/{request_id}/schema",
                json={"field_name": "image", "data_type": "image", "is_required": True}, headers=owner)

    def upload(name):
        return client.post(
            "/api/uploads/", params={"request_id": request_id},
            files={"file": (name, _photo(name), "image/jpeg")}, headers=contributor,
        ).json()["ai_validation"]

    right = upload("flower.jpg")
    assert "image_subject" in right["validators_applied"]
    assert not any(f["check"] == "image_wrong_subject" for f in right["top_findings"])

    wrong = upload("china.jpg")
    assert wrong["top_findings"][0]["check"] == "image_wrong_subject"
