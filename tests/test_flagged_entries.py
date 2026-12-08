import csv
import io

from app.database.connection import SessionLocal
from app.services.contribution_validation import reference_table
from tests.test_ai_validation_api import _csv_bytes, _login, client
from tests.test_automatic_validation import _new_request, _upload
from tests.test_numeric_anomaly import PLANTED, SCHEMA, _customers


OWNER = ("flagged_owner", "flagged_owner@example.com")
CONTRIBUTOR = ("flagged_contributor", "flagged_contributor@example.com")


def _setup():
    owner = _login(*OWNER)
    contributor = _login(*CONTRIBUTOR)
    request_id = _new_request(owner, [{k: v for k, v in field.items() if v is not None} for field in SCHEMA])
    rows = _customers(60) + PLANTED
    upload = _upload(contributor, request_id, "customers.csv", _csv_bytes(rows))
    return owner, contributor, request_id, upload["contribution_id"], len(rows)


def _clean_rows(owner, request_id):
    response = client.get(f"/api/ai-validation/requests/{request_id}/clean-data", headers=owner)
    assert response.status_code == 200
    return list(csv.DictReader(io.StringIO(response.text)))


def test_owner_reviews_flagged_entries():
    owner, contributor, request_id, contribution_id, total_rows = _setup()
    url = f"/api/ai-validation/requests/{request_id}/flagged"

    # Only the request owner may review.
    assert client.get(url, headers=contributor).status_code == 403

    listing = client.get(url, headers=owner).json()
    entries = [entry for entry in listing["entries"] if not entry["whole_file"]]
    assert len(entries) >= 3
    assert listing["counts"]["pending"] == listing["counts"]["total"]
    first, second = entries[0], entries[1]
    assert first["contributor"] == CONTRIBUTOR[0]
    assert first["values"] and first["findings"][0]["message"]

    # Remove one, keep another.
    decided = client.post(f"{url}/decisions", headers=owner, json={"decisions": [
        {"contribution_id": contribution_id, "row": first["row"], "decision": "removed"},
        {"contribution_id": contribution_id, "row": second["row"], "decision": "kept"},
    ]}).json()
    assert decided["counts"]["removed"] == 1 and decided["counts"]["kept"] == 1

    clean = _clean_rows(owner, request_id)
    assert len(clean) == total_rows - 1
    assert str(first["row"]) not in {row["source_row"] for row in clean}

    # Removed rows are no longer learned from.
    with SessionLocal() as db:
        assert len(reference_table(db, request_id)) == total_rows - 1

    # Remove everything still pending; the kept entry stays.
    counts = client.post(f"{url}/remove-all", headers=owner).json()["counts"]
    assert counts["pending"] == 0 and counts["kept"] == 1
    removed = counts["removed"]
    assert len(_clean_rows(owner, request_id)) == total_rows - removed

    # Undo brings a row back.
    client.post(f"{url}/decisions", headers=owner, json={"decisions": [
        {"contribution_id": contribution_id, "row": first["row"], "decision": None},
    ]})
    assert len(_clean_rows(owner, request_id)) == total_rows - removed + 1


def test_decisions_only_for_this_requests_contributions():
    owner, _, request_id, _, _ = _setup()
    response = client.post(
        f"/api/ai-validation/requests/{request_id}/flagged/decisions", headers=owner,
        json={"decisions": [{"contribution_id": 999999, "row": 1, "decision": "removed"}]},
    )
    assert response.status_code == 400
