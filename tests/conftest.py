"""
Test configuration.

Tests run against a throwaway SQLite database and temp folders so they never
touch your local PostgreSQL data or uploads. To run them against another
database, set TEST_DATABASE_URL.
"""

import os
import tempfile
from pathlib import Path


_TMP = Path(tempfile.mkdtemp(prefix="crowdmine-tests-"))

os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL", f"sqlite:///{_TMP / 'test.db'}"
)
os.environ.setdefault("JWT_SECRET_KEY", "crowdmine-test-secret")
os.environ["DATASET_DIR"] = str(_TMP / "datasets")

from app.services import file_upload  # noqa: E402

file_upload.UPLOAD_DIR = _TMP / "uploads"
