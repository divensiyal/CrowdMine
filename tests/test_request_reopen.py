from tests.test_ai_validation_api import _login, client


OWNER = ("reopen_owner", "reopen_owner@example.com")
OTHER = ("reopen_other", "reopen_other@example.com")


def test_closed_request_can_be_reopened_by_its_owner():
    owner = _login(*OWNER)
    other = _login(*OTHER)
    request_id = client.post(
        "/api/requests/", json={"title": "Reopen test", "target_records": 10}, headers=owner
    ).json()["request_id"]
    url = f"/api/requests/{request_id}"

    # Only closed requests can be reopened.
    assert client.put(f"{url}/reopen", headers=owner).status_code == 400
    client.put(f"{url}/publish", headers=owner)
    assert client.put(f"{url}/reopen", headers=owner).status_code == 400

    client.put(f"{url}/close", headers=owner)
    assert client.put(f"{url}/reopen", headers=other).status_code == 404

    response = client.put(f"{url}/reopen", headers=owner)
    assert response.status_code == 200
    assert response.json()["status"] == "published"
    assert client.get(url, headers=owner).json()["status"] == "published"
