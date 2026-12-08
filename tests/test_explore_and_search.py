import uuid

from tests.test_ai_validation_api import _login, client


OWNER = ("explore_owner", "explore_owner@example.com")
VISITOR = ("explore_visitor", "explore_visitor@example.com")


def _publish(headers, title, category=None, description="Explore test request"):
    body = {"title": title, "description": description, "target_records": 50}
    if category:
        body["category"] = category
    created = client.post("/api/requests/", json=body, headers=headers)
    assert created.status_code == 200, created.text
    request_id = created.json()["request_id"]
    assert client.put(f"/api/requests/{request_id}/publish", headers=headers).status_code == 200
    return request_id


def test_category_is_saved_and_validated():
    owner = _login(*OWNER)

    created = client.post(
        "/api/requests/",
        json={"title": "Tweets", "target_records": 10, "category": "NLP & Text"},
        headers=owner,
    )
    assert created.json()["category"] == "NLP & Text"

    request_id = created.json()["request_id"]
    assert client.get(f"/api/requests/{request_id}", headers=owner).json()["category"] == "NLP & Text"

    updated = client.put(f"/api/requests/{request_id}", json={"category": "Healthcare"}, headers=owner)
    assert updated.json()["category"] == "Healthcare"

    bad = client.post(
        "/api/requests/",
        json={"title": "x", "target_records": 1, "category": "Astrology"},
        headers=owner,
    )
    assert bad.status_code == 422


def test_explore_filters_by_words_and_category():
    owner = _login(*OWNER)
    visitor = _login(*VISITOR)
    tag = uuid.uuid4().hex[:8]

    nlp = _publish(owner, f"Hindi tweets {tag}", "NLP & Text")
    shoppers = _publish(owner, f"Shopper survey {tag}", "Consumer Research")
    unlabelled = _publish(owner, f"Misc data {tag}")

    def ids(**params):
        found = client.get("/api/requests/discover", params=params, headers=visitor).json()
        return {item["id"] for item in found}

    assert {nlp, shoppers, unlabelled} <= ids(q=tag)
    assert ids(q=tag, category="NLP & Text") == {nlp}
    assert ids(q=tag, category="Consumer Research") == {shoppers}
    # Requests without a category are listed under "Other".
    assert ids(q=tag, category="Other") == {unlabelled}

    item = next(i for i in client.get("/api/requests/discover", params={"q": tag}, headers=visitor).json() if i["id"] == nlp)
    assert item["owner_username"] == OWNER[0]
    assert item["category"] == "NLP & Text"
    assert item["contribution_count"] == 0

    # A user does not see their own requests in Explore.
    assert ids(q=tag) & {nlp} and not (client.get("/api/requests/discover", params={"q": tag}, headers=owner).json())


def test_public_search_and_profile_show_only_public_information():
    owner = _login(*OWNER)
    tag = uuid.uuid4().hex[:8]

    published = _publish(owner, f"Air quality readings {tag}", "Environment & Climate")
    draft = client.post(
        "/api/requests/", json={"title": f"Secret draft {tag}", "target_records": 5}, headers=owner
    ).json()["request_id"]

    # No login needed.
    results = client.get("/api/public/search", params={"q": tag}).json()
    request_ids = {item["id"] for item in results["requests"]}

    assert published in request_ids
    assert draft not in request_ids
    assert results["requests"][0]["category"] == "Environment & Climate"

    users = client.get("/api/public/search", params={"q": OWNER[0]}).json()["users"]
    assert any(user["username"] == OWNER[0] for user in users)

    profile = client.get(f"/api/public/users/{OWNER[0]}").json()
    assert published in {item["id"] for item in profile["requests"]}
    assert draft not in {item["id"] for item in profile["requests"]}
    assert "@" not in str(results) + str(profile)

    assert client.get("/api/public/users/nobody-here-123").status_code == 404

    categories = client.get("/api/public/categories").json()
    assert categories[-1]["name"] == "Other"
    assert next(c for c in categories if c["name"] == "Environment & Climate")["published_requests"] >= 1
