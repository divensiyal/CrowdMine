# CrowdMine

**A community-driven platform for data discovery, contribution, and exchange.**

A *requester* describes the dataset they need as a schema. The community
contributes records by uploading files or filling in a form generated from
that schema. Every contribution is validated, scored for quality and
standardized. The requester reviews contributions, and accepted ones are
merged into a deduplicated dataset that can be previewed, downloaded and shared.

---

## How it works

```
Requester                         Contributors                    Requester
─────────                         ────────────                    ─────────
Create request ─► Define schema ─► Discover request ─► Upload CSV / Excel / JSON
                  (types, rules)                      or fill the dynamic form
                       │                                        │
                       ▼                                        ▼
                    Publish                          Processing pipeline
                                                     ───────────────────
                                                     1. Parse file
                                                     2. Standardize headers/values
                                                     3. Compatibility check (columns)
                                                     4. Schema validation (row by row)
                                                     5. Duplicate detection
                                                     6. Quality score
                                                                │
                                                                ▼
                         Review (accept / reject) ◄── Validation report
                                   │
                                   ▼
                     Build dataset (integration + dedup)
                                   │
                                   ▼
                   Preview · Download (CSV / Excel / JSON) · Share
                   (private / restricted to named users / public)
```

### Features

| Area | What you can do |
| --- | --- |
| **Requests** | Create, edit, publish and close data requests with a target record count. You can see progress towards the target. |
| **Schema builder** | Field types: text, number, integer, boolean, date, datetime, email and URL. Each field can be required or optional, with min/max (value or text length), allowed values and a description. |
| **Contributions** | Upload **CSV, TSV, Excel (.xlsx) or JSON**, or enter records in a **dynamic form** built from the schema. A CSV template can be downloaded. |
| **Validation** | Column names are matched ignoring case, spaces, `_` and `-`. Values are checked and converted per type, with row-level error reports. |
| **Quality scoring** | Score = 50% validity + 30% completeness + 20% uniqueness. |
| **Review** | Requesters accept or reject contributions with feedback. Contributors can withdraw a contribution until it is accepted. |
| **Datasets** | Build or rebuild from accepted contributions, with deduplication (exact match or key columns). Preview, download as CSV/Excel/JSON, and share with chosen users by username. |

Contribution statuses: `validated` (passed checks, awaiting review) →
`accepted` / `rejected`, or `invalid` (no usable rows).

---

## Tech stack

- **Backend:** Python, FastAPI, SQLAlchemy, PostgreSQL, Pandas / NumPy, JWT auth
- **Frontend:** React 19, React Router, Vite

## Project structure

```
app/
├── main.py                 FastAPI app, CORS, routers
├── api/                    Route handlers (auth, requests, schema, uploads,
│                           contributions, datasets, + standalone service APIs)
├── core/                   JWT, password hashing, auth + access-control helpers
├── database/               Engine/session, init_db (creates tables + adds new columns)
├── models/                 SQLAlchemy models
├── schemas/                Pydantic request/response models
├── processing/
│   ├── pipeline.py         Contribution pipeline (parse → … → quality)
│   └── dataset_builder.py  Merge accepted contributions into a dataset
└── services/               Building blocks: file parsing, schema validation,
                            compatibility, standardization, duplicates,
                            quality, integration, progress
frontend/src/
├── pages/                  Requests, contribute, contributions, datasets, profile…
├── components/data/        Validation report, data table, progress bar
├── services/api/           API client per resource
└── utils/schema.js         Schema helpers (rules text, CSV template)
tests/                      Pytest suite (runs on a temporary SQLite DB)
```

---

## Getting started

### 1. Backend

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env              # then set DATABASE_URL and JWT_SECRET_KEY
uvicorn app.main:app --reload
```

The API runs at http://localhost:8000. Interactive docs are at
http://localhost:8000/docs.

Tables are created automatically on startup. If you already have a database
from an earlier version, any **new columns are added automatically**, so you
don't need to drop anything.

### 2. Frontend

```bash
cd frontend
cp .env.example .env              # VITE_API_BASE_URL=http://localhost:8000
npm install
npm run dev
```

Open http://localhost:5173.

### 3. Tests

```bash
pytest
```

Tests use a throwaway SQLite database and temporary folders. They never
touch your PostgreSQL data. To run them against Postgres, set
`TEST_DATABASE_URL`.

---

## Environment variables

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `DATABASE_URL` | ✅ | — | SQLAlchemy URL, e.g. `postgresql://user:pass@localhost:5432/crowdmine` |
| `JWT_SECRET_KEY` | ✅ | — | Secret used to sign access tokens |
| `CORS_ORIGINS` | | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins |
| `DATASET_DIR` | | `storage/datasets` | Where built datasets are written |
| `VITE_API_BASE_URL` | | `http://localhost:8000` | Frontend → API base URL |

---

## Main API endpoints

All endpoints except register/login/health need `Authorization: Bearer <token>`.

| Method | Path | Description |
| --- | --- | --- |
| POST | `/api/auth/register`, `/api/auth/login`, `/api/auth/refresh` | Accounts and tokens |
| GET / PUT | `/api/users/me`, `/api/users/me/password` | Profile and password |
| POST / GET | `/api/requests/` | Create / list your requests (with progress) |
| GET | `/api/requests/discover?search=` | Published requests from others, with schema |
| GET / PUT / DELETE | `/api/requests/{id}` | Request details (visible to all once published) |
| PUT | `/api/requests/{id}/publish`, `/close` | Change request status |
| POST / GET / PUT / DELETE | `/api/requests/{id}/schema[/{field_id}]` | Schema builder (editable while draft) |
| GET | `/api/requests/{id}/progress` | Accepted vs target records |
| GET | `/api/requests/{id}/contributions` | Contributions received (requester only) |
| POST | `/api/requests/{id}/dataset` | Build or rebuild the dataset from accepted contributions |
| POST | `/api/uploads/?request_id=` | Upload a file contribution (runs the pipeline) |
| POST | `/api/contributions/form` | Submit form records (runs the pipeline) |
| GET | `/api/contributions/`, `/api/contributions/{id}` | Your contributions; details with report and preview |
| PUT | `/api/contributions/{id}/review` | Accept or reject (requester) |
| DELETE | `/api/contributions/{id}` | Withdraw (contributor, until accepted) |
| GET / POST / PUT / DELETE | `/api/datasets/[{id}]` | Datasets you can see / own |
| GET | `/api/datasets/{id}/preview`, `/download?format=csv\|json\|xlsx` | Preview and download |
| POST / DELETE | `/api/datasets/{id}/access[/{user_id}]` | Share a restricted dataset by username |

The individual processing services can also be called on their own, for
demos or testing: `/api/compatibility`, `/api/quality`, `/api/standardization`,
`/api/duplicates`, `/api/integration` and `/api/validation`.
