# AI validation API (for the frontend)

Every contribution to a dataset request is now checked automatically:

- **On submit:** uploading a file runs the full check. The contribution gets a status, and the upload response includes a short summary.
- **While entering:** records being typed can be checked against the data already collected for the request, before they are submitted.

All endpoints need the usual login header, `Authorization: Bearer <access_token>`, using the `access_token` from `POST /api/auth/login`. Interactive docs for all of them are at `http://127.0.0.1:8000/docs`, under **File Upload** and **AI-Assisted Validation**.

## Status values

**Contribution status** (on a contribution and in the review queue):

| Status | Meaning | Suggested display |
|---|---|---|
| `validated` | Checked; nothing flagged | Green: "Passed checks" |
| `needs_review` | At least one finding with status `fail` or `review` | Amber: "Needs review" |
| `invalid` | The file could not be read (broken CSV, damaged ZIP) | Red: "Invalid file" |
| `uploaded` | Saved, but the automatic check itself failed | Grey: "Not checked" |

**Finding status** (each problem found):

| Status | Meaning |
|---|---|
| `fail` | A definite problem: a broken schema rule, or an unreadable or missing image |
| `review` | Flagged by the AI as unusual; a person should look. Unusual is not proof of an error |
| `warning` | Worth knowing, not necessarily wrong (for example a column not in the schema) |

**Record status** (from `check-records`): `ok`, `review` or `fail`, the worst status among that record's findings.

## The finding object

Every problem, from any check, has the same shape:

```json
{
  "row": 10,
  "field": "monthly_spend",
  "check": "required",
  "status": "fail",
  "message": "Required field 'monthly_spend' is empty",
  "method": "schema_rules",
  "score": null,
  "score_type": null,
  "recommended_action": "Correct or reject this value"
}
```

| Field | Notes |
|---|---|
| `row` | Data row in the uploaded file; row 1 is the first line after the CSV header (for a ZIP, the first image in its CSV). `null` for file-level findings |
| `field` | The column involved. Some checks name two, e.g. `"monthly_spend vs monthly_income"` or `"income by city"` |
| `check` | Machine-readable kind of problem, e.g. `required`, `category_typo`, `image_blurry`. Useful for icons or grouping |
| `message` | A complete sentence for the user. Show it as is |
| `recommended_action` | A short instruction for the user. Show it as is |
| `method` | Which part produced it: `schema_rules`, `isolation_forest`, `relationship_model`, `categorical_anomaly`, `datetime_anomaly`, `text_anomaly`, `image_anomaly` or `format_anomaly` |
| `score`, `score_type` | Optional technical detail. **Scores are not probabilities: do not show them as percentages.** Show them only in a details view, if at all |

Findings from `check-records` have `record` (1, 2, … in the order sent) instead of `row`.

## 1. Upload a contribution (checked automatically)

`POST /api/uploads/?request_id={request_id}`, sent as `multipart/form-data` with the file in a field named `file`.

- **Accepted file types:** `.csv`, `.json`, `.txt` and `.zip`, up to 50 MB.
- **ZIP files** hold images, optionally with one CSV listing each image's details (for example `image,label,price`). The CSV's image column is matched to the files by name.
- **Wait time:** the request finishes only after the check has run. That can take a few seconds for large files, so show a loading state.

Example response, shortened:

```json
{
  "message": "File uploaded successfully",
  "contribution_id": 98,
  "file": {
    "original_filename": "demo_customers.csv",
    "stored_filename": "d46a9b35-….csv",
    "file_path": "uploads\\7\\16\\d46a9b35-….csv",
    "file_size": 15120
  },
  "validation": {"valid": true, "errors": []},
  "ai_validation": {
    "status": "needs_review",
    "total_rows": 500,
    "valid_rows": 475,
    "invalid_rows": 25,
    "missing_values": 5,
    "findings_by_status": {"warning": 1, "fail": 25, "review": 42},
    "flagged_rows": 43,
    "quality_score": 0.97,
    "validators_applied": ["numeric_anomaly", "categorical_anomaly", "format_anomaly"],
    "top_findings": [ /* up to 10 finding objects, "fail" first */ ]
  }
}
```

- `validation` is the basic file check. If it fails, `ai_validation` is `{"status": "invalid", "reason": "..."}` and has no other fields.
- `quality_score` runs from 0 to 1. It is `null` when the request has no schema fields.
- If the check itself crashes, `ai_validation` is `{"status": "uploaded", "reason": "AI validation failed: ..."}`. The file is still saved.

## 2. Check records while entering them

`POST /api/ai-validation/check-records`

Use this while a contributor fills in a form, before they submit.

```json
{
  "request_id": 16,
  "records": [
    {"age": "34", "monthly_income": "52000", "monthly_spend": "15800", "visits_per_month": "7", "satisfaction": "4", "gender": "Female"},
    {"age": "29", "monthly_income": "520000", "monthly_spend": "15200", "visits_per_month": "6", "satisfaction": "5", "gender": "Femal"}
  ]
}
```

- **Keys** are the request's schema field names. **Values** can be strings or numbers.
- **Up to 100 records** per call. Nothing is saved.
- **When to call it:** when the contributor leaves a field, finishes a record, or presses a "Check" button. **Not on every keystroke:** each call compares the records with up to 5,000 earlier rows.

Response, shortened:

```json
{
  "request_id": 16,
  "records_checked": 2,
  "reference_rows": 1000,
  "status": "fail",
  "records": [
    {"record": 1, "status": "ok"},
    {"record": 2, "status": "fail"}
  ],
  "findings": [
    {
      "record": 2,
      "field": "gender",
      "check": "category_typo",
      "status": "review",
      "message": "gender='Femal' looks like a misspelling of 'Female', which appears 475 times (similarity 0.83). This row also failed the schema rule checks",
      "method": "categorical_anomaly",
      "score": 0.833,
      "score_type": "string_similarity",
      "recommended_action": "Check whether 'Femal' should be 'Female'"
    }
  ],
  "validators_applied": ["numeric_anomaly", "categorical_anomaly", "format_anomaly"]
}
```

- Use `records[].status` to mark each record in the form, and the findings' `field` to highlight the input.
- A field not in the schema gives a `warning` finding with check `unknown_field`.
- **Before enough data exists** (fewer than 20 earlier rows), only the schema rules can run. The response then has a `"note"` explaining this. Show it as an info message, not an error.

## 3. Full report for one contribution

`GET /api/ai-validation/contributions/{contribution_id}`

Only the contributor and the request owner can read it; anyone else gets 403. It returns 404 if the contribution doesn't exist or has no report.

```json
{
  "contribution_id": 98,
  "request_id": 16,
  "status": "needs_review",
  "checked_at": "2026-10-22T21:05:12.123+05:30",
  "report": {
    "schema_fields_used": 6,
    "status": "completed",
    "summary": { /* same counts as in the upload response */ },
    "schema_validation": {"status": "completed", "reason": null},
    "profile": { /* what each column was detected as */ },
    "strategies": {
      "applied": [
        {"validator": "numeric_anomaly", "description": "…", "reason": "Applies to columns: age, monthly_income, …", "status": "completed", "findings": 27}
      ],
      "not_applied": [
        {"validator": "datetime_anomaly", "description": "…", "reason": "No date columns in this file"}
      ],
      "uncovered_columns": []
    },
    "findings": [ /* every finding object */ ],
    "quality": {"status": "completed", "quality_score": 0.97, "validity_rate": 0.95, "completeness_rate": 0.99, "duplicate_rate": 0.0, "duplicate_records": 0}
  }
}
```

Suggested report page:
- **Header:** status badge, quality score, and the counts from `summary`.
- **Main list:** the findings, filterable by `status` and grouped by `row`.
- **"How this was checked" panel:** `strategies.applied`, `strategies.not_applied` and `uncovered_columns`, so users can see which checks did and did not run.

## 4. Review queue for a request owner

`GET /api/ai-validation/requests/{request_id}/contributions`

Owner only; anyone else gets 403. Problem contributions come first: `invalid`, then `needs_review`, `uploaded` and `validated`.

```json
{
  "request_id": 16,
  "contributions": [
    {
      "contribution_id": 98,
      "user_id": 7,
      "file_name": "demo_customers.csv",
      "status": "needs_review",
      "summary": { /* same fields as ai_validation in the upload response, or null */ }
    }
  ]
}
```

`summary` is `null` for contributions uploaded before automatic checking existed.

## 5. Re-run the check on a stored file (optional)

`POST /api/ai-validation/?request_id={request_id}&file_path={file_path}`

This returns a full report, like `report` in section 3, without saving it. `file_path` is the value from the upload response, and only the uploader or the request owner may use it. The normal flow doesn't need this endpoint.

## Schema fields for images

For image requests, add a schema field with `"data_type": "image"`. Its values are the image file names inside the uploaded ZIP.

## Errors

| Code | When |
|---|---|
| 400 | File outside the uploads folder, file not of this request, or file unreadable |
| 401 / 403 | Not logged in, or not allowed to see this request or contribution |
| 404 | Request, contribution or report not found |
| 422 | Request body is invalid, e.g. no records, or more than 100, in `check-records` |

Error bodies look like `{"detail": "..."}`.

## Testing locally

1. From the `backend` folder, run `python -m evaluation.setup_demo`. It prints a demo login and two request IDs: a customer survey and a product photo collection.
2. Upload `evaluation/demo_customers.csv` or `evaluation/demo_images.zip` to the matching request.
3. Compare the results with `evaluation/demo_answer_key.md` and `evaluation/demo_images_answer_key.md`.

## Already built in the frontend

The endpoints above are already wired into the React app:

| Where | What it shows |
|---|---|
| `src/services/api/aiValidation.js` | `checkRecords`, `getContributionReport`, `getRequestReviewQueue` |
| `src/components/validation/` | `StatusBadge`, `ValidationSummary`, `FindingsList` (with status filter) and `RecordEntry` (check-while-typing table), plus `validation.css` |
| Contribute page (`/requests/:id/contribute`) | Two tabs. **Upload a file** shows the automatic check after upload. **Enter records** checks typed records against earlier data (when a field is left or on "Check records"), highlights flagged fields, and submits the records as a CSV through the normal upload. Hidden for requests with an `image` field. |
| Contribution details (`/contributions/:id`) | The full report: summary, findings, and "How this was checked" |
| My Contributions (`/contributions`) | Status badges |
| Request details (`/requests/:id`, owner) | A Contributions section: the review queue, problems first |
| Schema builder | New types: Whole number (`integer`) and Image (`image`) |

Related changes outside the AI endpoints:

- **CORS:** the backend now allows `http://localhost:5173` and `http://127.0.0.1:5173`. Other addresses can be added with a comma-separated `CORS_ORIGINS` line in the backend `.env`.
- **`GET /api/contributions/{id}`** now also lets the request owner read a contribution made to their request, so the review queue's links work.
- **Contribute page schema:** the page now takes the schema from the `discover` response. `GET /api/requests/{id}/schema` is owner-only, so contributors previously always saw "Dataset request not found" and no fields.
- **`frontend/.env`:** create it from `frontend/.env.example` (`VITE_API_BASE_URL=http://127.0.0.1:8000`).

## Running both locally

1. Backend, from `backend`: `python -m uvicorn app.main:app`
2. Frontend, from `backend/frontend`: `npm install` once, then `npm run dev`, and open http://localhost:5173
3. Demo data: `python -m evaluation.setup_demo` creates a request owner (`demo@crowdmine.example.com`) and a contributor (`contributor@crowdmine.example.com`), both with password `CrowdMineDemo123!`. Log in as the contributor to contribute; log in as the owner to review.

## Instant feedback (added later)

### `suggestion` on findings

Every finding now also has `"suggestion"`: a likely correct value when there is an obvious one, otherwise `null`.

- Category typos and capitalisation variants suggest the common spelling ("Femal" → "Female").
- Values outside a field's allowed list suggest the closest allowed value, if one is close enough.

The frontend uses it for a one-click **"Use 'Female'"** button.

### `POST /api/ai-validation/precheck?request_id={request_id}`

Call this the moment a file is chosen, before uploading. Send it as `multipart/form-data` with the file in a field named `file`. **Nothing is saved.**

- **Accepted files:** what uploads accept (`.csv`, `.json`, `.txt`, `.zip`) plus single images (`.jpg`, `.jpeg`, `.png`, `.gif`, `.bmp`, `.webp`, `.tif`, `.tiff`).
- **Small files are compared with earlier data.** Fewer than 20 rows are compared with the request's earlier rows. A single image, or a ZIP of fewer than 20 images, is compared with up to 300 images already collected for the request. That's how a blurred photo or a copy of an earlier photo is caught on its own.

Response:

```json
{
  "file_name": "blurry_mug.jpg",
  "status": "needs_review",
  "summary": { "total_rows": 1, "flagged_rows": 1, "reference_images": 240, "...": "same fields as ai_validation" },
  "findings": [ /* up to 50 fail/review findings, "fail" first */ ],
  "findings_total": 3
}
```

If the file can't be used at all, the response is instead `{"file_name": "...", "status": "invalid", "errors": ["..."], "findings": []}`.

### Single images can be uploaded

`POST /api/uploads/` now accepts a single image as well. It's stored as a one-image ZIP (`file.file_path` ends in `.zip`), so it goes through the same image checks and reports as an image collection.

### Where this appears in the frontend

| File | What it does |
|---|---|
| `src/components/validation/FieldComment.jsx` | The pop-up comment beside a typed field: severity, message, recommended action and the one-click suggestion. It follows the field when scrolling and closes on ×, Escape or a click outside. |
| `src/components/validation/RecordEntry.jsx` | Checks about 0.6 s after typing stops. If the edited field has findings, the comment opens there; clicking any highlighted field reopens its comment. Only the newest check's result is shown. |
| `src/components/validation/FilePrecheck.jsx` | The comment box under the upload area after a file is chosen: checking, looks good, or N possible problems, with "Choose another file" and "Upload anyway". |
| `src/components/validation/checkLabels.js` | Short titles for each `check` ("Possible typo", "Looks blurry", …) |

## AI review from the first record (added later)

Records are now AI-checked even when a request has no data yet. The `check-records` and `precheck` responses, and the upload summary, include `reference_source`, which says what the records were compared with:

| `reference_source` | Meaning |
|---|---|
| `request` | 20 or more earlier rows of this request |
| `similar_requests` | Fewer than 20 of its own, so rows from other requests' contributions with the same field names were added |
| `none` | Nothing to learn from; only the schema rules and the **built-in knowledge** checked the records. A `note` explains this; show it as information. |

The built-in knowledge (`method: "knowledge_priors"`) needs no data and can produce these `check` values: `text_unlikely_english` (a pre-trained English character model; see "Text model training" below), `text_other_script`, `implausible_value` (age, percentage, rating, latitude, longitude, year, negative amounts), `implausible_date`, `invalid_email`, `invalid_url`, `invalid_phone`. Single images are also checked for heavy blur without earlier images.

## Categories, Explore and public search (added later)

- **Request categories.** `POST /api/requests/` and `PUT /api/requests/{id}` accept `"category"`, one of: Consumer Research, NLP & Text, Computer Vision, Healthcare, Finance & Economics, Environment & Climate, Transport & Geospatial, Education, Social Science, Other. Any other value gives a 422. Requests without one count as "Other".
- **`GET /api/requests/discover?q=&category=`** returns other people's published requests, filtered by words in the title or description and by category. Each item now also has `category`, `owner_username` and `contribution_count`.
- **Public endpoints (no login; never return emails, drafts or non-public datasets):**
  - `GET /api/public/categories`: every category with its number of published requests
  - `GET /api/public/search?q=`: `{requests, datasets, users}` matching the words
  - `GET /api/public/users/{username}`: a user's published requests, public datasets and contribution count
- **Frontend pages:**
  - `/explore`: the Explore dashboard with category chips (logged in)
  - `/search`: search results (public)
  - `/users/:username`: public profiles
  - the search bar is in the navigation bar and on the home page

## Unusual is not wrong: contributor confirmations (added later)

- **Two kinds of findings.** A `fail` breaks a rule (a required value is empty, the type is wrong). A `review` from these checks only means the value is **rare** compared with the data collected so far, so it may well be correct: `numeric_anomaly`, `relationship_anomaly`, `category_group_deviation`, `category_combination`, `date_outlier`, `future_date`, `text_length`, `text_off_topic`, `image_unusual_content`, `image_small_for_set`. The pop-up shows these as "… · is this correct?" with a **Yes, it's correct** button.
- **Relationships are judged on two scales.** For columns that are always positive (money, weights, …), a pair such as spend vs income is fitted both on the plain values and on a log scale (proportions). A row is flagged only if it is far off on **both**. So a high earner with proportional spending (income 999999, spend 300000) is not called a broken relationship. A low spender is not flagged either.
- **Amounts are never flagged for their number of digits.** In columns whose names say they hold amounts (income, price, spend, salary, …), a longer number is just a bigger amount. The `format` check skips them, and the numeric checks judge the size. Codes such as phone numbers and PIN codes are still checked for length.

### `POST /api/ai-validation/contributions/{contribution_id}/confirmations`

Only the contributor who uploaded the contribution may call this (anyone else gets 403). It records which unusual values they confirmed as correct. The record-entry form calls it right after a successful upload.

```json
{ "confirmations": [ { "row": 1, "field": "monthly_income", "checks": ["numeric_anomaly", "relationship_anomaly"] } ] }
```

- `row` is the row number in the uploaded file.
- `checks` is optional. If given, only those checks are confirmed.
- At most 500 confirmations per call.
- Only `review` findings can be confirmed. Rule failures (`fail`) never are.

Response: `{"contribution_id": 12, "confirmed": 2}`. Each matching finding in the stored report gets `"confirmed_by_contributor": true`, and both summaries get `confirmed_findings`. The report shows a "✓ Confirmed by contributor" badge on those findings and the line "N unusual values were confirmed as correct by the contributor."

## Does the image show what was asked for? (CLIP, added later)

- **What it does.** Each newly uploaded image is compared with what the request asks for, using **CLIP**, an open image–text model trained on about 400 million internet images with their captions. It runs locally on the CPU through ONNX Runtime and needs no internet or API key while checking. Up to 20 photos at a time are checked with the large, more accurate model (ViT-L/14, about 1 s a photo); bigger batches with the fast one (ViT-B/32, about 0.07 s a photo). Each label is described in 8 phrasings that are averaged.
- **Where the subject comes from.** Phrases like "Photos of mugs …", "Images of cats and dogs", "pictures of potholes" in the request title, the request description or the image field's description. A short image field description such as "Tomato leaf" also counts. If none is found, the check is skipped and listed under `strategies.not_applied` with the reason. Requesters should describe their images that way.
- **Finding:** `check: "image_wrong_subject"`, `method: "image_subject"`, for example `image='cat.jpg' does not look like a mug: it looks like a cat (66% likely; 0% for what was asked)`.
  - It's `fail` when the image is clearly something else.
  - It's `review` when the image could still be what was asked, but something else clearly dominates.
  - It's listed first, before other findings for that image.
- **Replaces the colour comparison.** When the subject is known, the `image_unusual_content` ("looks unlike the other images") finding is no longer given for those images. A real mug photo is not flagged just because the earlier photos look different.
- **Tuned and tested on 362 real photos of 45 subjects.** The photos come from Wikimedia Commons (`python -m evaluation.build_photo_benchmark`). Of 720 photos downloaded, every one was checked by eye, and 358 that do not clearly show their subject were left out; they are listed in `evaluation/photo_benchmark_review.json`. Examples: "Prairie dog" under dog, "Operation Teapot" nuclear tests under teapot. The subjects include lookalike groups (mug/cup/teapot/vase, cow/water buffalo/horse/goat/sheep, car/truck/bus).
  - **How it was run.** Each subject plays the requested subject in turn. Settings were chosen on half of the photos, for the best balance of wrong photos caught and correct photos wrongly flagged. Results are on the other half only (`python -m evaluation.tune_image_subject`, written to `evaluation/image_subject_results.md`).

    | | Correct photos wrongly flagged | Wrong photos caught |
    |---|---|---|
    | Before tuning (fast model, one phrasing) | 10.9% | 99.2% |
    | Large model, up to 20 photos | **2.9%** | **99.1%** |
    | Fast model, bigger batches | **3.4%** | 96.9% |

  - **Tried and not adopted:** using the photos already collected for a request ("trust photos like the collected ones", or "flag photos unlike them"). It let many more wrong photos through (catch rate about 93%), so the check relies on the text description alone.
- **Setup:** `python -m pip install -r requirements.txt` (adds `onnxruntime`, `tokenizers`), then `python -m evaluation.download_clip` once. That's about 580 MB for both models into `backend/ai_models/`, which is not committed; `--fast-only` downloads only the 150 MB fast model. Without any model the check is skipped with that reason.
- **Cow demo.** `python -m evaluation.setup_cow_demo` creates the published request "Cow photo collection (AI validation demo)". It has the fields `image`, `breed` and `weight_kg`. The script uploads about 36 real cow photos from Wikimedia Commons (each checked with CLIP to really show a cow) as the demo contributor. It also saves photos to try by hand in `evaluation/try_photos/`: another cow (should pass), and a horse, a dog and a goat (should be flagged). The photos are downloaded on each setup and not committed. Their sources and licences are listed in `evaluation/cow_photo_sources.md`.
- **Images without a request's other fields.** When a single image or a ZIP without a CSV is uploaded to a request that also needs fields such as `label`, the "missing column" finding now says so and explains how to provide them (a ZIP with one CSV listing each image's file name with its fields).

## Flagged entries: the requester removes or keeps (added later)

Only the request owner may call these (403 otherwise). A decision is stored in the new `entry_decisions` table. **Uploaded files are never changed, and every decision can be undone.** Removed entries are left out of the clean data download and out of the data the AI learns from in later checks (this request's own rows and images, and rows borrowed by similar requests).

| Endpoint | What it does |
|---|---|
| `GET /api/ai-validation/requests/{request_id}/flagged` | Every flagged row or image (newest contributions first) |
| `POST /api/ai-validation/requests/{request_id}/flagged/decisions` | Body `{"decisions": [{"contribution_id": 12, "row": 3, "decision": "removed"}]}`. `decision` is `"removed"`, `"kept"` or `null` (undo). Up to 5000 per call. 400 if a contribution isn't part of this request. |
| `POST /api/ai-validation/requests/{request_id}/flagged/remove-all` | Removes every entry still pending. Kept entries stay kept. |
| `GET /api/ai-validation/requests/{request_id}/flagged/{contribution_id}/{row}/image` | The image of a flagged image entry (for thumbnails) |
| `GET /api/ai-validation/requests/{request_id}/clean-data` | All contributed rows without the removed ones, with `contribution_id` and `source_row` columns. It's a CSV, or for images a ZIP with the kept images and a `data.csv` listing them. |

Each item returned by the `/flagged` list has these fields:
- `contribution_id`, `contributor`, `file_name`, `uploaded_at`
- `row` (0 = the whole file) and `whole_file`
- `values` (the row's data) and `image`
- `status` (`fail`/`review`) and `confirmed_by_contributor`
- `findings` (check, status, field, message, recommended_action)
- `decision`

The response also has `counts: {total, pending, removed, kept}`. For a one-row file (a single photo), problems with the file and with its only row are one entry.

Frontend: `src/components/validation/FlaggedEntries.jsx`, shown on the request page below "Contributions" for the owner. It has:
- filters: To decide / Removed / Kept / All
- per-entry Keep, Remove and Undo
- select several, then Keep / Remove / Undo selected
- **Remove all flagged** (asks for confirmation)
- **Download clean data**
- image thumbnails, with the flagged values highlighted

## Text model training (added later)

`text_unlikely_english` uses a character model ("which letter usually follows which") trained by `python -m evaluation.train_text_prior`.

- **What it trains on.** The 20 Newsgroups posts (mostly American English), plus about 5,900 English Wikipedia articles on Indian places, people, food, festivals and culture, and their titles. The Indian text is cached in `evaluation/text_corpus/` and not committed. Before, it trained on the newsgroups only.
- **Held out for testing.** Every fifth Wikipedia article is held out: never trained on, used only to set the alarm level and report results. The alarm level is set on short pieces (2–4 words, or an article title), because typed form values are short. Same held-out data for both models:

  | Held-out test | Before | After |
  |---|---|---|
  | Real Indian names and places wrongly flagged (695 titles) | 29.1% | **1.6%** |
  | Short Indian phrases wrongly flagged | 2.4% | **0.2%** |
  | Short American phrases wrongly flagged | 1.35% | **0.5%** |
  | Keyboard mashing caught | 99.6% | 98.4% |

  A hand-written list of 39 Indian names, places and foods (never used in training) went from 6 wrong flags to 0.

