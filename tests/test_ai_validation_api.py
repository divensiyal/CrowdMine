import csv
import io

from fastapi.testclient import TestClient

from app.main import app
from tests.test_numeric_anomaly import PLANTED, _customers

client = TestClient(app)

PASSWORD = "Test12345!"


def _login(username, email):
    client.post(
        "/api/auth/register",
        json={"username": username, "email": email, "password": PASSWORD},
    )

    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": PASSWORD},
    )

    assert login.status_code == 200

    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _csv_bytes(rows):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)

    return output.getvalue().encode("utf-8")


def _setup_request_and_upload(headers):
    request = client.post(
        "/api/requests/",
        json={
            "title": "AI validation test dataset",
            "description": "Customer behaviour test data",
            "target_records": 100,
        },
        headers=headers,
    )
    assert request.status_code == 200
    request_id = request.json()["request_id"]

    field = client.post(
        f"/api/requests/{request_id}/schema",
        json={
            "field_name": "age",
            "data_type": "integer",
            "is_required": True,
            "min_value": 18,
            "max_value": 100,
        },
        headers=headers,
    )
    assert field.status_code == 200

    upload = client.post(
        "/api/uploads/",
        params={"request_id": request_id},
        files={"file": ("customers.csv", _csv_bytes(_customers(50) + PLANTED), "text/csv")},
        headers=headers,
    )
    assert upload.status_code == 200

    return request_id, upload.json()["file"]["file_path"]


def test_ai_validation_endpoint_full_flow():
    headers = _login("ai_validation_owner", "ai_validation_owner@example.com")
    request_id, file_path = _setup_request_and_upload(headers)

    response = client.post(
        "/api/ai-validation/",
        params={"request_id": request_id, "file_path": file_path},
        headers=headers,
    )

    assert response.status_code == 200

    report = response.json()
    review_rows = {
        finding["row"]
        for finding in report["findings"]
        if finding["method"] in ("isolation_forest", "relationship_model")
    }

    assert report["schema_fields_used"] == 1
    assert report["summary"]["total_rows"] == 53
    assert {51, 52, 53} <= review_rows
    assert report["strategies"]["applied"][0]["validator"] == "numeric_anomaly"
    assert report["quality"]["status"] == "completed"
    assert 0 < report["quality"]["quality_score"] <= 1


def test_other_user_cannot_validate_file():
    owner = _login("ai_validation_owner", "ai_validation_owner@example.com")
    request_id, file_path = _setup_request_and_upload(owner)

    stranger = _login("ai_validation_stranger", "ai_validation_stranger@example.com")

    response = client.post(
        "/api/ai-validation/",
        params={"request_id": request_id, "file_path": file_path},
        headers=stranger,
    )

    assert response.status_code == 403


def test_file_outside_uploads_is_rejected():
    headers = _login("ai_validation_owner", "ai_validation_owner@example.com")
    request_id, _ = _setup_request_and_upload(headers)

    response = client.post(
        "/api/ai-validation/",
        params={"request_id": request_id, "file_path": ".env"},
        headers=headers,
    )

    assert response.status_code == 400


def test_requires_login():
    response = client.post(
        "/api/ai-validation/",
        params={"request_id": 1, "file_path": "x.csv"},
    )

    assert response.status_code in (401, 403)


def test_old_validation_endpoint_still_validates_own_upload():
    headers = _login("ai_validation_owner", "ai_validation_owner@example.com")
    _, file_path = _setup_request_and_upload(headers)

    response = client.post(
        "/api/validation/",
        params={"file_path": file_path},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {"valid": True, "errors": []}


def test_old_validation_endpoint_blocks_other_files():
    owner = _login("ai_validation_owner", "ai_validation_owner@example.com")
    _, file_path = _setup_request_and_upload(owner)
    stranger = _login("ai_validation_stranger", "ai_validation_stranger@example.com")

    secrets = client.post(
        "/api/validation/",
        params={"file_path": ".env"},
        headers=owner,
    )
    other_user = client.post(
        "/api/validation/",
        params={"file_path": file_path},
        headers=stranger,
    )
    no_login = client.post(
        "/api/validation/",
        params={"file_path": file_path},
    )

    assert secrets.status_code == 400
    assert other_user.status_code == 403
    assert no_login.status_code in (401, 403)
