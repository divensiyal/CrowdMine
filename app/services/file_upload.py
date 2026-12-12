import json
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile


UPLOAD_DIR = Path("uploads")
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB

# Tabular formats the contribution pipeline can validate against a schema.
ALLOWED_EXTENSIONS = {
    ".csv",
    ".tsv",
    ".xlsx",
    ".json",
}


def _contribution_folder(user_id: int, request_id: int) -> Path:
    folder = UPLOAD_DIR / str(user_id) / str(request_id)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


async def save_uploaded_file(
    file: UploadFile,
    user_id: int,
    request_id: int,
):
    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="File name is required"
        )

    extension = Path(file.filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported file type: {extension or 'none'}. "
                "Upload a CSV, TSV, Excel (.xlsx) or JSON file."
            )
        )

    upload_path = _contribution_folder(user_id, request_id)

    stored_filename = f"{uuid4()}{extension}"
    file_path = upload_path / stored_filename

    total_size = 0

    with file_path.open("wb") as output:
        while chunk := await file.read(1024 * 1024):
            total_size += len(chunk)

            if total_size > MAX_FILE_SIZE:
                output.close()
                file_path.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=413,
                    detail="File size exceeds 50 MB limit"
                )

            output.write(chunk)

    return {
        "original_filename": file.filename,
        "stored_filename": stored_filename,
        "file_path": str(file_path),
        "file_size": total_size,
    }


def save_form_records(
    records: list[dict],
    user_id: int,
    request_id: int,
) -> str:
    """Persist form-entered records as a JSON file, like an upload."""
    file_path = _contribution_folder(user_id, request_id) / f"{uuid4()}.json"

    with file_path.open("w", encoding="utf-8") as output:
        json.dump(records, output, ensure_ascii=False, default=str)

    return str(file_path)


def resolve_upload_path(file_path: str) -> Path | None:
    """Return the resolved path only if it lives inside UPLOAD_DIR."""
    try:
        resolved = Path(file_path).resolve()
        root = UPLOAD_DIR.resolve()
    except (OSError, RuntimeError):
        return None

    if resolved == root or root not in resolved.parents:
        return None

    return resolved
