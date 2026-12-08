from tests.test_ai_validation_api import _csv_bytes, _login, client
from tests.test_categorical_anomaly import _customers as country_customers
from tests.test_numeric_anomaly import PLANTED, SCHEMA, _customers


OWNER = ("auto_validation_owner", "auto_validation_owner@example.com")
CONTRIBUTOR = ("auto_validation_contributor", "auto_validation_contributor@example.com")
STRANGER = ("auto_validation_stranger", "auto_validation_stranger@example.com")


def _new_request(headers, schema):
    request_id = client.post(
        "/api/requests/",
        json={"title": "Automatic validation test", "target_records": 500},
        headers=headers,
    ).json()["request_id"]

    for field in schema:
        assert client.post(f"/api/requests/{request_id}/schema", json=field, headers=headers).status_code == 200

    return request_id


def _upload(headers, request_id, name, data):
    response = client.post(
        "/api/uploads/",
        params={"request_id": request_id},
        files={"file": (name, data, "text/csv")},
        headers=headers,
    )
    assert response.status_code == 200
    return response.json()


def test_upload_is_checked_automatically():
    owner = _login(*OWNER)
    contributor = _login(*CONTRIBUTOR)
    request_id = _new_request(owner, [{k: v for k, v in SCHEMA[0].items() if v is not None}])

    upload = _upload(contributor, request_id, "customers.csv", _csv_bytes(_customers(50) + PLANTED))
    ai = upload["ai_validation"]

    assert ai["status"] == "needs_review"
    assert ai["flagged_rows"] >= 3
    assert "numeric_anomaly" in ai["validators_applied"]
    assert len(ai["top_findings"]) <= 10

    # The contribution's own status follows the check.
    contribution = client.get(f"/api/contributions/{upload['contribution_id']}", headers=contributor).json()
    assert contribution["status"] == "needs_review"

    # The full report is saved and can be read back.
    report = client.get(f"/api/ai-validation/contributions/{upload['contribution_id']}", headers=contributor)
    assert report.status_code == 200
    flagged = {f["row"] for f in report.json()["report"]["findings"] if f["status"] in ("fail", "review")}
    assert {51, 52, 53} <= flagged


def test_unreadable_upload_is_invalid():
    owner = _login(*OWNER)
    request_id = _new_request(owner, [])

    upload = _upload(owner, request_id, "broken.csv", b"a,b\n1,2,3\n4\n")

    assert upload["validation"]["valid"] is False
    assert upload["ai_validation"]["status"] == "invalid"


def test_records_are_checked_while_entering():
    owner = _login(*OWNER)
    request_id = _new_request(owner, [
        {"field_name": "country", "data_type": "string"},
        {"field_name": "currency", "data_type": "string"},
        {"field_name": "city", "data_type": "string"},
        {"field_name": "gender", "data_type": "string"},
        {"field_name": "income", "data_type": "integer", "min_value": 0},
    ])

    # Before any data exists only the schema rules can help.
    early = client.post(
        "/api/ai-validation/check-records",
        json={"request_id": request_id, "records": [{"country": "India", "income": "-5"}]},
        headers=owner,
    ).json()
    assert "note" in early
    assert early["status"] == "fail"

    rows = country_customers(300)
    for row in rows:
        del row["customer_id"]
    _upload(owner, request_id, "earlier.csv", _csv_bytes(rows))

    response = client.post(
        "/api/ai-validation/check-records",
        json={"request_id": request_id, "records": [
            {"country": "India", "currency": "INR", "city": "Mumbai", "gender": "Male", "income": "91000"},
            {"country": "India", "currency": "INR", "city": "Pune", "gender": "Femal", "income": "41000"},
            {"country": "India", "currency": "USD", "city": "Delhi", "gender": "Male", "income": "60000"},
            {"country": "UK", "currency": "GBP", "city": "Leeds", "gender": "Male", "income": "70000", "colour": "red"},
        ]},
        headers=owner,
    )
    assert response.status_code == 200
    result = response.json()

    checks = {}
    for finding in result["findings"]:
        checks.setdefault(finding["record"], set()).add(finding["check"])

    assert result["reference_rows"] == 300
    assert "note" not in result
    assert 1 not in checks
    assert "category_typo" in checks[2]
    assert "category_combination" in checks[3]
    assert checks[4] == {"unknown_field"}
    assert [r["status"] for r in result["records"]] == ["ok", "review", "review", "ok"]

    # Submitting a few records as a file checks them against the same
    # earlier data, so the typo is still caught after submission.
    small = _upload(owner, request_id, "entered-records.csv", _csv_bytes([
        {"country": "India", "currency": "INR", "city": "Mumbai", "gender": "Male", "income": "91000"},
        {"country": "India", "currency": "INR", "city": "Pune", "gender": "Femal", "income": "41000"},
    ]))["ai_validation"]

    assert small["status"] == "needs_review"
    assert small["reference_rows"] == 300
    assert small["total_rows"] == 2
    assert any(f["check"] == "category_typo" and f["row"] == 2 for f in small["top_findings"])


def test_reports_are_private_and_owner_sees_review_queue():
    owner = _login(*OWNER)
    contributor = _login(*CONTRIBUTOR)
    stranger = _login(*STRANGER)
    request_id = _new_request(owner, [])

    upload = _upload(contributor, request_id, "customers.csv", _csv_bytes(_customers(50) + PLANTED))
    report_url = f"/api/ai-validation/contributions/{upload['contribution_id']}"

    assert client.get(report_url, headers=owner).status_code == 200
    assert client.get(report_url, headers=stranger).status_code == 403

    # The request owner can open the contribution itself; others cannot.
    contribution_url = f"/api/contributions/{upload['contribution_id']}"
    assert client.get(contribution_url, headers=owner).status_code == 200
    assert client.get(contribution_url, headers=stranger).status_code == 404

    queue_url = f"/api/ai-validation/requests/{request_id}/contributions"
    assert client.get(queue_url, headers=contributor).status_code == 403

    queue = client.get(queue_url, headers=owner).json()["contributions"]
    assert queue[0]["status"] == "needs_review"
    assert queue[0]["summary"]["flagged_rows"] >= 3
