"""
End-to-end CrowdMine workflow:

requester creates request + schema -> publishes -> contributor discovers it
-> uploads CSV / Excel / form data -> pipeline validates and scores
-> requester reviews -> builds dataset -> preview / download / share.
"""

import io
import json
from uuid import uuid4

import pandas as pd
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def _user(prefix: str) -> dict:
    tag = uuid4().hex[:8]
    username = f"{prefix}_{tag}"
    email = f"{username}@example.com"
    password = "Password123!"

    response = client.post("/api/auth/register", json={
        "username": username,
        "email": email,
        "password": password,
    })
    assert response.status_code == 200, response.text

    login = client.post("/api/auth/login", json={
        "email": email,
        "password": password,
    })
    assert login.status_code == 200

    return {
        "id": login.json()["user_id"],
        "username": username,
        "headers": {"Authorization": f"Bearer {login.json()['access_token']}"},
    }


def _create_request(owner, fields, target=10, publish=True):
    response = client.post("/api/requests/", headers=owner["headers"], json={
        "title": "City survey",
        "description": "Residents and the cities they live in",
        "target_records": target,
    })
    assert response.status_code == 200
    request_id = response.json()["request_id"]

    for field in fields:
        added = client.post(
            f"/api/requests/{request_id}/schema",
            headers=owner["headers"],
            json=field,
        )
        assert added.status_code == 200, added.text

    if publish:
        published = client.put(
            f"/api/requests/{request_id}/publish", headers=owner["headers"]
        )
        assert published.status_code == 200, published.text

    return request_id


SCHEMA = [
    {"field_name": "name", "data_type": "text", "is_required": True},
    {"field_name": "age", "data_type": "integer", "is_required": True,
     "min_value": 0, "max_value": 120},
    {"field_name": "email", "data_type": "email", "is_required": True},
    {"field_name": "city", "data_type": "text", "is_required": False,
     "allowed_values": ["Bangalore", "Mumbai", "Delhi"]},
]


def _upload(user, request_id, filename, content: bytes):
    return client.post(
        f"/api/uploads/?request_id={request_id}",
        headers=user["headers"],
        files={"file": (filename, content)},
    )


def test_full_contribution_workflow():
    owner = _user("requester")
    contributor = _user("contributor")
    stranger = _user("stranger")

    request_id = _create_request(owner, SCHEMA, target=10)

    # --- contributors can discover and read published requests -----------
    discovered = client.get(
        "/api/requests/discover", headers=contributor["headers"]
    ).json()
    match = next(r for r in discovered if r["id"] == request_id)
    assert len(match["schema"]) == 4
    assert match["schema"][3]["allowed_values"] == ["Bangalore", "Mumbai", "Delhi"]

    detail = client.get(
        f"/api/requests/{request_id}", headers=contributor["headers"]
    )
    assert detail.status_code == 200
    assert detail.json()["is_owner"] is False

    schema = client.get(
        f"/api/requests/{request_id}/schema", headers=contributor["headers"]
    )
    assert schema.status_code == 200
    assert [f["field_name"] for f in schema.json()] == [
        "name", "age", "email", "city"
    ]

    # --- CSV upload with some bad rows -----------------------------------
    csv_content = (
        "Name,AGE,Email,City\n"
        "Asha Rao,29,asha@example.com,bangalore\n"
        "Ravi K,34,ravi@example.com,Mumbai\n"
        "Bad Age,200,bad@example.com,Delhi\n"
        "No Email,40,,Delhi\n"
    ).encode()

    csv_upload = _upload(contributor, request_id, "people.csv", csv_content)
    assert csv_upload.status_code == 200, csv_upload.text
    csv_body = csv_upload.json()
    assert csv_body["status"] == "validated"
    assert csv_body["validation"]["valid"] is True
    assert csv_body["validation"]["summary"]["valid_records"] == 2
    assert csv_body["validation"]["summary"]["invalid_records"] == 2
    assert {e["field"] for e in csv_body["validation"]["row_errors"]} == {
        "age", "email"
    }
    csv_id = csv_body["contribution_id"]

    # --- Excel upload, one record duplicates the CSV ----------------------
    buffer = io.BytesIO()
    pd.DataFrame([
        {"name": "Asha Rao", "age": 29, "email": "asha@example.com",
         "city": "Bangalore"},
        {"name": "Meera S", "age": 22, "email": "meera@example.com",
         "city": None},
    ]).to_excel(buffer, index=False)

    xlsx_upload = _upload(contributor, request_id, "more.xlsx", buffer.getvalue())
    assert xlsx_upload.status_code == 200, xlsx_upload.text
    assert xlsx_upload.json()["validation"]["summary"]["valid_records"] == 2
    xlsx_id = xlsx_upload.json()["contribution_id"]

    # --- Dynamic form contribution -----------------------------------------
    form = client.post("/api/contributions/form", headers=contributor["headers"], json={
        "request_id": request_id,
        "records": [
            {"name": "Kiran", "age": "51", "email": "kiran@example.com",
             "city": "Delhi"},
        ],
        "notes": "Entered by hand",
    })
    assert form.status_code == 200, form.text
    assert form.json()["status"] == "validated"
    form_id = form.json()["contribution_id"]

    # --- Incompatible file: required column missing -------------------------
    incompatible = _upload(
        contributor, request_id, "partial.csv", b"name,age\nAsha,29\n"
    )
    assert incompatible.status_code == 200
    assert incompatible.json()["status"] == "invalid"
    assert incompatible.json()["validation"]["compatibility"][
        "missing_required_columns"
    ] == ["email"]
    invalid_id = incompatible.json()["contribution_id"]

    # --- Unsupported file type is rejected before processing ---------------
    unsupported = _upload(contributor, request_id, "notes.txt", b"hello")
    assert unsupported.status_code == 400

    # --- Contributor sees their history; details include the report -------
    mine = client.get("/api/contributions/", headers=contributor["headers"]).json()
    assert {c["id"] for c in mine} >= {csv_id, xlsx_id, form_id, invalid_id}

    csv_detail = client.get(
        f"/api/contributions/{csv_id}", headers=contributor["headers"]
    ).json()
    assert csv_detail["report"]["summary"]["total_records"] == 4
    assert csv_detail["preview"][0]["city"] == "Bangalore"
    assert csv_detail["can_review"] is False

    assert client.get(
        f"/api/contributions/{csv_id}", headers=stranger["headers"]
    ).status_code == 404

    # --- Requester reviews --------------------------------------------------
    received = client.get(
        f"/api/requests/{request_id}/contributions", headers=owner["headers"]
    )
    assert received.status_code == 200
    assert len(received.json()) == 4
    assert received.json()[0]["contributor_username"] == contributor["username"]

    assert client.get(
        f"/api/requests/{request_id}/contributions",
        headers=contributor["headers"],
    ).status_code == 404

    assert client.put(
        f"/api/contributions/{csv_id}/review",
        headers=contributor["headers"],
        json={"decision": "accept"},
    ).status_code == 403

    for contribution_id in (csv_id, xlsx_id, form_id):
        reviewed = client.put(
            f"/api/contributions/{contribution_id}/review",
            headers=owner["headers"],
            json={"decision": "accept", "notes": "Looks good"},
        )
        assert reviewed.status_code == 200
        assert reviewed.json()["status"] == "accepted"

    assert client.put(
        f"/api/contributions/{invalid_id}/review",
        headers=owner["headers"],
        json={"decision": "accept"},
    ).status_code == 400

    progress = client.get(
        f"/api/requests/{request_id}/progress", headers=owner["headers"]
    ).json()
    assert progress["accepted_records"] == 5
    assert progress["percent_complete"] == 50.0

    # --- Accepted contributions cannot be withdrawn; invalid ones can -------
    assert client.delete(
        f"/api/contributions/{csv_id}", headers=contributor["headers"]
    ).status_code == 400
    assert client.delete(
        f"/api/contributions/{invalid_id}", headers=contributor["headers"]
    ).status_code == 200

    # --- Build the dataset (integration + dedup) ----------------------------
    built = client.post(
        f"/api/requests/{request_id}/dataset", headers=owner["headers"], json={}
    )
    assert built.status_code == 200, built.text
    built_body = built.json()
    assert built_body["record_count"] == 4
    assert built_body["skipped_duplicates"] == 1
    assert built_body["quality_score"] is not None
    dataset_id = built_body["dataset_id"]

    # Rebuilding updates the same dataset instead of creating another one.
    rebuilt = client.post(
        f"/api/requests/{request_id}/dataset", headers=owner["headers"]
    )
    assert rebuilt.json()["dataset_id"] == dataset_id

    # --- Preview + download ---------------------------------------------------
    preview = client.get(
        f"/api/datasets/{dataset_id}/preview", headers=owner["headers"]
    )
    assert preview.status_code == 200
    assert preview.json()["columns"] == ["name", "age", "email", "city"]
    assert preview.json()["total_records"] == 4

    for fmt, content_type in (
        ("csv", "text/csv"),
        ("json", "application/json"),
        ("xlsx", "spreadsheetml"),
    ):
        download = client.get(
            f"/api/datasets/{dataset_id}/download?format={fmt}",
            headers=owner["headers"],
        )
        assert download.status_code == 200
        assert content_type in download.headers["content-type"]

    rows = json.loads(client.get(
        f"/api/datasets/{dataset_id}/download?format=json",
        headers=owner["headers"],
    ).content)
    assert len(rows) == 4
    # Values keep their validated types (age is a number, not "29").
    assert rows[0] == {
        "name": "Asha Rao", "age": 29,
        "email": "asha@example.com", "city": "Bangalore",
    }
    assert rows[2]["name"] == "Meera S" and rows[2]["city"] is None

    csv_text = client.get(
        f"/api/datasets/{dataset_id}/download?format=csv",
        headers=owner["headers"],
    ).content.decode("utf-8-sig")
    assert csv_text.splitlines()[0] == "name,age,email,city"
    assert "Meera S,22,meera@example.com," in csv_text

    # --- Sharing: private -> restricted with access by username ---------------
    assert client.get(
        f"/api/datasets/{dataset_id}/preview", headers=contributor["headers"]
    ).status_code == 403

    client.put(
        f"/api/datasets/{dataset_id}",
        headers=owner["headers"],
        json={"visibility": "restricted"},
    )
    granted = client.post(
        f"/api/datasets/{dataset_id}/access",
        headers=owner["headers"],
        json={"username": contributor["username"]},
    )
    assert granted.status_code == 200, granted.text

    shared = client.get(
        f"/api/datasets/{dataset_id}", headers=contributor["headers"]
    )
    assert shared.status_code == 200
    assert shared.json()["is_owner"] is False
    assert client.get(
        f"/api/datasets/{dataset_id}/preview", headers=contributor["headers"]
    ).status_code == 200

    owner_view = client.get(
        f"/api/datasets/{dataset_id}", headers=owner["headers"]
    ).json()
    assert owner_view["access_list"][0]["username"] == contributor["username"]

    # Only the owner can change or delete it.
    assert client.put(
        f"/api/datasets/{dataset_id}",
        headers=contributor["headers"],
        json={"title": "Hijacked"},
    ).status_code == 403

    # --- Requests with contributions can't be deleted, only closed -----------
    assert client.delete(
        f"/api/requests/{request_id}", headers=owner["headers"]
    ).status_code == 400
    assert client.put(
        f"/api/requests/{request_id}/close", headers=owner["headers"]
    ).status_code == 200

    closed_upload = _upload(contributor, request_id, "late.csv", csv_content)
    assert closed_upload.status_code == 400


def test_draft_requests_stay_private_and_need_a_schema():
    owner = _user("drafter")
    other = _user("visitor")

    request_id = _create_request(owner, [], publish=False)

    assert client.get(
        f"/api/requests/{request_id}", headers=other["headers"]
    ).status_code == 404
    assert client.get(
        f"/api/requests/{request_id}/schema", headers=other["headers"]
    ).status_code == 404

    # Cannot publish an empty schema.
    assert client.put(
        f"/api/requests/{request_id}/publish", headers=owner["headers"]
    ).status_code == 400

    # Unknown data types are rejected by the schema builder.
    bad_type = client.post(
        f"/api/requests/{request_id}/schema",
        headers=owner["headers"],
        json={"field_name": "x", "data_type": "spaceship"},
    )
    assert bad_type.status_code == 422

    client.post(
        f"/api/requests/{request_id}/schema",
        headers=owner["headers"],
        json={"field_name": "x", "data_type": "text"},
    )

    # Uploads are refused until the request is published.
    assert _upload(other, request_id, "a.csv", b"x\n1\n").status_code == 400

    # Draft with schema fields deletes cleanly (no FK errors).
    assert client.delete(
        f"/api/requests/{request_id}", headers=owner["headers"]
    ).status_code == 200


def test_standalone_datasets_belong_to_their_creator():
    owner = _user("dsowner")
    other = _user("dsother")

    created = client.post("/api/datasets/", headers=owner["headers"], json={
        "title": "Standalone",
        "visibility": "public",
    })
    dataset_id = created.json()["dataset_id"]

    # Public, so others can view it...
    assert client.get(
        f"/api/datasets/{dataset_id}", headers=other["headers"]
    ).status_code == 200

    # ...but before the ownership fix anyone could edit or delete it.
    assert client.put(
        f"/api/datasets/{dataset_id}",
        headers=other["headers"],
        json={"title": "Changed"},
    ).status_code == 403
    assert client.delete(
        f"/api/datasets/{dataset_id}", headers=other["headers"]
    ).status_code == 403

    # No generated data yet.
    assert client.get(
        f"/api/datasets/{dataset_id}/preview", headers=owner["headers"]
    ).status_code == 404

    assert client.delete(
        f"/api/datasets/{dataset_id}", headers=owner["headers"]
    ).status_code == 200


def test_validation_endpoint_is_confined_to_uploads():
    user = _user("validator")

    response = client.post(
        "/api/validation/?file_path=/etc/passwd", headers=user["headers"]
    )
    assert response.status_code == 400


def test_token_refresh_and_health():
    user = _user("refresher")

    refreshed = client.post("/api/auth/refresh", headers=user["headers"])
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]

    assert client.get("/api/health").json() == {"status": "healthy"}
