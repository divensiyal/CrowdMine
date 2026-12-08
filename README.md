# CrowdMine

CrowdMine is a collaborative platform for collecting and building datasets. Anyone can post a dataset request. Contributors upload records and photos. AI-assisted validation flags bad entries before they reach the dataset.

- **Backend:** FastAPI + SQLAlchemy + PostgreSQL (`app/`)
- **Frontend:** React + Vite (`frontend/`)
- **AI validation:** schema checks, numeric/categorical/text/image anomaly checks, and a CLIP image-subject check (`app/services/ai_validation/`). See [docs/ai-validation-api.md](docs/ai-validation-api.md).

## Requirements

- Python 3.11
- Node.js 20+
- PostgreSQL (any recent version)

## Setup

### 1. Clone

```bash
git clone https://github.com/divensiyal/CrowdMine.git
cd CrowdMine
```

### 2. Database

Create an empty PostgreSQL database named `crowdmine`. The tables are created automatically the first time the backend starts.

```bash
psql -U postgres -c "CREATE DATABASE crowdmine;"
```

### 3. Backend

```bash
python -m venv venv
# Windows:      venv\Scripts\activate
# macOS/Linux:  source venv/bin/activate

pip install -r requirements.txt
```

Copy `.env.example` to `.env`, then set `DATABASE_URL` (your Postgres user and password) and `JWT_SECRET_KEY`.

Download the CLIP models used by the image check. They are about 580 MB, which is too large for GitHub, so they aren't in the repo.

```bash
python -m evaluation.download_clip              # both models
python -m evaluation.download_clip --fast-only  # only the fast one (~150 MB)
```

Without the models the app still runs. The image-subject check is skipped and reports why.

Start the API:

```bash
uvicorn app.main:app --reload
```

The API runs at http://127.0.0.1:8000, with interactive docs at http://127.0.0.1:8000/docs.

### 4. Frontend

In a second terminal:

```bash
cd frontend
npm install
cp .env.example .env    # Windows: copy .env.example .env
npm run dev
```

Open http://localhost:5173.

## Tests

The tests run against the database in `.env`, so the backend setup must be done first.

```bash
pip install pytest
python -m pytest tests
```

## Project layout

```
app/            FastAPI app: api/ routes, models/, schemas/, services/
frontend/       React + Vite client
tests/          Backend tests
evaluation/     Benchmarks, demo data and the model download script
docs/           API documentation
```
