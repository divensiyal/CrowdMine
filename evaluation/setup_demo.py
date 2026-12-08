"""
Prepares the CrowdMine AI-validation demos.

Run from the backend folder:
    python -m evaluation.setup_demo

It does three things:
1. Creates (or reuses) two demo accounts and two published dataset
   requests in your local database through the real API: a customer
   survey with 6 schema fields and a product photo collection with 3,
   owned by the demo account. The contributor account can find both
   on the frontend's Requests page and contribute to them.
2. Writes evaluation/demo_images.zip: 60 product photos with 8 planted
   problems, plus a CSV of their details.
3. Writes an answer key for each demo file: what the AI validation will
   report, compared with the problems that were deliberately planted.

The demo account only exists in your local database.
"""

import json
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from app.services.ai_validation.framework import run_validation, run_validation_on_table
from app.services.schema_validation import load_table
from tests.image_fixtures import build_image_zip


EVALUATION_DIR = Path(__file__).parent

DEMO_USERNAME = "crowdmine_demo"
DEMO_EMAIL = "demo@crowdmine.example.com"
DEMO_PASSWORD = "CrowdMineDemo123!"

# A second account that contributes to the demo requests, because the
# frontend only offers requests owned by someone else for contribution.
CONTRIBUTOR_USERNAME = "crowdmine_contributor"
CONTRIBUTOR_EMAIL = "contributor@crowdmine.example.com"

CUSTOMER_REQUEST = {
    "title": "Customer behaviour survey (AI validation demo)",
    "description": "Monthly income, spending and visit data per customer",
    "target_records": 500,
    "category": "Consumer Research",
}

IMAGE_REQUEST = {
    "title": "Product photo collection (AI validation demo)",
    "description": "Photos of mugs with their price, uploaded as a ZIP",
    "target_records": 60,
    "category": "Computer Vision",
}

IMAGE_SCHEMA = [
    {"field_name": "image", "data_type": "image", "is_required": True},
    {"field_name": "label", "data_type": "string", "is_required": True, "allowed_values": ["mug"]},
    {"field_name": "price", "data_type": "number", "is_required": True, "min_value": 0},
]

IMAGE_PROBLEMS = {
    "image_unreadable": "Corrupt file (not really an image)",
    "image_too_small": "Shrunk to 16x12 pixels",
    "image_blurry": "Heavily blurred",
    "image_too_dark": "Brightness reduced to 5%",
    "image_blank": "Plain grey image with no content",
    "image_near_duplicate": "Resized, brightened copy of row 3",
    "image_unusual_content": "Stripy pattern instead of a product photo",
    "image_missing": "Listed in the CSV but not in the ZIP",
}


def _client_and_headers(username=DEMO_USERNAME, email=DEMO_EMAIL):
    client = TestClient(app)

    client.post(
        "/api/auth/register",
        json={"username": username, "email": email, "password": DEMO_PASSWORD},
    )

    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": DEMO_PASSWORD},
    )
    login.raise_for_status()

    return client, {"Authorization": f"Bearer {login.json()['access_token']}"}


def get_or_create_request(details: dict, schema: list[dict]) -> int:
    client, headers = _client_and_headers()

    existing = client.get("/api/requests/", headers=headers)
    existing.raise_for_status()
    found = [request for request in existing.json() if request["title"] == details["title"]]

    if found:
        request_id, status = found[0]["id"], found[0]["status"]
        # Demo requests made before categories existed get theirs now.
        if not found[0].get("category"):
            client.put(
                f"/api/requests/{request_id}",
                json={"category": details["category"]},
                headers=headers,
            ).raise_for_status()
    else:
        request = client.post("/api/requests/", json=details, headers=headers)
        request.raise_for_status()
        request_id, status = request.json()["request_id"], "draft"

        for field in schema:
            response = client.post(f"/api/requests/{request_id}/schema", json=field, headers=headers)
            response.raise_for_status()

    # Published so the contributor can find it on the Requests page.
    if status == "draft":
        client.put(f"/api/requests/{request_id}/publish", headers=headers).raise_for_status()

    return request_id


def _flagged_rows(report: dict) -> dict:
    flagged = {}
    for finding in report["findings"]:
        if finding["row"] is not None and finding["status"] in ("fail", "review"):
            flagged.setdefault(finding["row"], []).append(finding)
    return flagged


def write_answer_key(schema: list[dict]) -> dict:
    table = load_table(str(EVALUATION_DIR / "demo_customers.csv"))
    labels = pd.read_csv(EVALUATION_DIR / "demo_labels.csv")
    label_by_row = dict(zip(labels["row"], labels["label"]))

    report = run_validation_on_table(table, schema)
    flagged = _flagged_rows(report)

    lines = [
        "# Demo answer key: customer survey",
        "",
        "What `POST /api/ai-validation/` reports for `demo_customers.csv` with "
        "the demo schema, compared with the errors that were deliberately "
        "injected (`demo_labels.csv`). Generated by `python -m evaluation.setup_demo`.",
        "",
        "Row numbers count data rows: row 1 is the line after the CSV header.",
        "",
        "## Flagged rows",
        "",
        "| Row | Customer | Flagged by | True label | Correct? | Message |",
        "|---|---|---|---|---|---|",
    ]

    for row in sorted(flagged):
        findings = flagged[row]
        methods = sorted({finding["method"] for finding in findings})
        label = label_by_row[row]
        message = findings[0]["message"].replace("|", "/")

        lines.append(
            f"| {row} | {table.loc[row - 1, 'customer_id']} | {', '.join(methods)} "
            f"| {label} | {'yes' if label != 'clean' else 'FALSE ALARM'} | {message} |"
        )

    missed = [
        (row, label) for row, label in label_by_row.items()
        if label != "clean" and row not in flagged
    ]

    lines += [
        "",
        "## Injected errors that were not flagged",
        "",
        "| Row | Customer | True label |",
        "|---|---|---|",
    ]
    lines += [
        f"| {row} | {table.loc[row - 1, 'customer_id']} | {label} |"
        for row, label in missed
    ]

    false_alarms = sum(label_by_row[row] == "clean" for row in flagged)
    caught = len(flagged) - false_alarms

    lines += [
        "",
        f"**Summary:** {caught} of {caught + len(missed)} injected errors flagged, "
        f"{false_alarms} false alarms.",
    ]

    (EVALUATION_DIR / "demo_answer_key.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "caught": caught,
        "injected": caught + len(missed),
        "false_alarms": false_alarms,
    }


def write_image_demo() -> dict:
    path = EVALUATION_DIR / "demo_images.zip"
    planted = build_image_zip(path)

    report = run_validation(str(path), IMAGE_SCHEMA)
    flagged = _flagged_rows(report)

    lines = [
        "# Demo answer key: product photos",
        "",
        "What `POST /api/ai-validation/` reports for `demo_images.zip` (60 product "
        "photos plus `details.csv`) with the product photo schema. Generated by "
        "`python -m evaluation.setup_demo`.",
        "",
        "Row numbers follow `details.csv`: row 1 is the first image listed.",
        "",
        "## Planted problems",
        "",
        "| Row | What was planted | Caught by | Report says |",
        "|---|---|---|---|",
    ]

    for row, check in sorted(planted.items()):
        findings = flagged.get(row, [])
        checks = ", ".join(sorted({f["check"] for f in findings})) or "NOT CAUGHT"
        message = findings[0]["message"].replace("|", "/") if findings else ""
        lines.append(f"| {row} | {IMAGE_PROBLEMS[check]} | {checks} | {message} |")

    false_alarms = {row: findings for row, findings in flagged.items() if row not in planted}
    lines += ["", "## Other flagged rows (false alarms)", ""]
    if false_alarms:
        lines += ["| Row | Check | Report says |", "|---|---|---|"]
        for row, findings in sorted(false_alarms.items()):
            lines.append(f"| {row} | {findings[0]['check']} | {findings[0]['message'].replace('|', '/')} |")
    else:
        lines.append("None.")

    caught = sum(row in flagged for row in planted)
    lines += [
        "",
        f"**Summary:** {caught} of {len(planted)} planted problems flagged, "
        f"{len(false_alarms)} false alarms.",
    ]

    (EVALUATION_DIR / "demo_images_answer_key.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {"caught": caught, "planted": len(planted), "false_alarms": len(false_alarms)}


if __name__ == "__main__":
    customer_schema = json.loads(
        (EVALUATION_DIR / "demo_schema.json").read_text(encoding="utf-8")
    )

    _client_and_headers(CONTRIBUTOR_USERNAME, CONTRIBUTOR_EMAIL)
    customer_request = get_or_create_request(CUSTOMER_REQUEST, customer_schema)
    image_request = get_or_create_request(IMAGE_REQUEST, IMAGE_SCHEMA)
    customers = write_answer_key(customer_schema)
    images = write_image_demo()

    print("Demo is ready.")
    print(f"  Request owner: {DEMO_EMAIL} / {DEMO_PASSWORD}")
    print(f"  Contributor:   {CONTRIBUTOR_EMAIL} / {DEMO_PASSWORD}")
    print()
    print(f"  Customer demo: request_id {customer_request}, upload {EVALUATION_DIR / 'demo_customers.csv'}")
    print(
        f"    Expected: {customers['caught']} of {customers['injected']} injected errors "
        f"flagged, {customers['false_alarms']} false alarms (evaluation/demo_answer_key.md)"
    )
    print(f"  Image demo:    request_id {image_request}, upload {EVALUATION_DIR / 'demo_images.zip'}")
    print(
        f"    Expected: {images['caught']} of {images['planted']} planted problems "
        f"flagged, {images['false_alarms']} false alarms (evaluation/demo_images_answer_key.md)"
    )
