"""
Build a request's dataset from its accepted contributions.

Accepted contributions are merged in the order they were submitted using the
existing integration service, which skips records already present (either
exact duplicates, or records with the same values in ``key_columns``).
The result is written to disk as JSON (keeping value types) and can be
previewed or downloaded as CSV / JSON / Excel.
"""

import json
import os
from pathlib import Path

import pandas as pd

from app.processing.pipeline import load_clean_records
from app.services.dataset_integration import integrate_datasets


DATASET_DIR = Path(os.getenv("DATASET_DIR", "storage/datasets"))


def build_records(contributions, key_columns: list[str] | None = None):
    records: list[dict] = []
    skipped_duplicates = 0
    contributed_records = 0
    weighted_quality = 0.0

    for contribution in contributions:
        new_records = load_clean_records(contribution.processed_file_path)
        contributed_records += len(new_records)

        if contribution.quality_score is not None:
            weighted_quality += contribution.quality_score * len(new_records)

        result = integrate_datasets(records, new_records, key_columns)
        records = result["records"]
        skipped_duplicates += result["skipped_duplicates"]

    quality_score = (
        round(weighted_quality / contributed_records, 2)
        if contributed_records
        else None
    )

    return {
        "records": records,
        "contributed_records": contributed_records,
        "skipped_duplicates": skipped_duplicates,
        "quality_score": quality_score,
    }


def write_dataset_file(
    request_id: int,
    dataset_id: int,
    records: list[dict],
    column_order: list[str],
) -> str:
    """Store the typed records as JSON; CSV/Excel/JSON exports are made from it."""
    folder = DATASET_DIR / str(request_id)
    folder.mkdir(parents=True, exist_ok=True)

    path = folder / f"dataset_{dataset_id}.json"

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            {"columns": column_order, "records": records},
            file,
            ensure_ascii=False,
            default=str,
        )

    return str(path)


def load_dataset(file_path: str | None):
    """Return ``(columns, records)`` for a built dataset, or ``None``."""
    if not file_path or not Path(file_path).exists():
        return None

    if file_path.endswith(".json"):
        with open(file_path, "r", encoding="utf-8") as file:
            data = json.load(file)

        return data.get("columns", []), data.get("records", [])

    # Older datasets may have been stored as CSV.
    frame = pd.read_csv(file_path, dtype=str, keep_default_na=False)
    return list(frame.columns), frame.to_dict(orient="records")


def to_frame(columns: list[str], records: list[dict]) -> pd.DataFrame:
    # object dtype keeps ints as ints and empty values as blanks in exports
    return pd.DataFrame(records, columns=columns, dtype=object)
