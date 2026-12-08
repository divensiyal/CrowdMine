import zipfile
from pathlib import PurePosixPath

import pandas as pd


IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff")

# Limits that protect the server from "zip bombs": small archives that
# unpack to enormous sizes.
MAX_ARCHIVE_FILES = 5000
MAX_UNCOMPRESSED_BYTES = 500 * 1024 * 1024  # 500 MB
MAX_IMAGE_BYTES = 25 * 1024 * 1024  # 25 MB

# Column name used when the ZIP has no CSV of image details.
DEFAULT_IMAGE_COLUMN = "image"


class ArchiveError(ValueError):
    pass


def _normalise(name: str) -> str:
    return str(name).strip().replace("\\", "/").lstrip("./").lower()


def _is_unsafe(name: str) -> bool:
    # Names that could point outside the upload folder if ever extracted.
    path = PurePosixPath(name.replace("\\", "/"))
    return name.startswith(("/", "\\")) or ":" in path.parts[0] or ".." in path.parts


def _is_ignored(name: str) -> bool:
    # macOS adds __MACOSX/ folders and ._ files to ZIPs; hidden files are
    # not part of the dataset.
    return any(part.startswith(".") or part == "__MACOSX" for part in PurePosixPath(name).parts)


class ImageArchive:
    # Reads images straight out of the ZIP in memory; nothing is
    # extracted to disk.

    def __init__(self, path: str):
        if not zipfile.is_zipfile(path):
            raise ArchiveError("File is not a valid ZIP archive")

        self.zip = zipfile.ZipFile(path)
        members = [info for info in self.zip.infolist() if not info.is_dir()]

        if len(members) > MAX_ARCHIVE_FILES:
            raise ArchiveError(f"ZIP contains more than {MAX_ARCHIVE_FILES} files")

        unsafe = [info.filename for info in members if _is_unsafe(info.filename)]
        if unsafe:
            raise ArchiveError(f"ZIP contains unsafe file paths: {unsafe[:5]}")

        if sum(info.file_size for info in members) > MAX_UNCOMPRESSED_BYTES:
            raise ArchiveError("ZIP unpacks to more than 500 MB")

        members = [info for info in members if not _is_ignored(info.filename)]

        self.images = [
            info.filename for info in members
            if info.filename.lower().endswith(IMAGE_EXTENSIONS)
        ]
        self.metadata_files = [
            info.filename for info in members
            if info.filename.lower().endswith(".csv")
        ]
        self.sizes = {info.filename: info.file_size for info in members}

        # Images can be referenced by full path or, when unambiguous, by
        # file name alone, ignoring capitals.
        self._by_name = {}
        base_names = {}
        for name in self.images:
            self._by_name[_normalise(name)] = name
            base_names.setdefault(_normalise(PurePosixPath(name).name), []).append(name)

        for base, names in base_names.items():
            if len(names) == 1:
                self._by_name.setdefault(base, names[0])

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        self.zip.close()

    def resolve(self, reference) -> str | None:
        return self._by_name.get(_normalise(reference))

    def read(self, name: str) -> bytes:
        if self.sizes[name] > MAX_IMAGE_BYTES:
            raise ArchiveError(f"{name} is larger than 25 MB")

        return self.zip.read(name)

    def corrupt_member(self) -> str | None:
        # Checks every file's checksum; returns the first damaged one.
        return self.zip.testzip()


def check_archive(path: str) -> dict:
    # Structural check used when a ZIP is uploaded.
    try:
        with ImageArchive(path) as archive:
            errors = []

            if not archive.images:
                errors.append("ZIP contains no image files")

            if len(archive.metadata_files) > 1:
                errors.append("ZIP may contain at most one CSV of image details")

            damaged = archive.corrupt_member()
            if damaged:
                errors.append(f"ZIP file is damaged: {damaged}")

    except (ArchiveError, zipfile.BadZipFile) as error:
        return {"valid": False, "errors": [str(error)]}

    return {"valid": not errors, "errors": errors}


def load_image_table(path: str) -> tuple[pd.DataFrame, str]:
    # One row per image. With a CSV inside the ZIP, its rows are used and
    # the column that names the images is found automatically; images the
    # CSV does not mention are added as extra rows.
    with ImageArchive(path) as archive:
        if not archive.images:
            raise ArchiveError("ZIP contains no image files")

        if len(archive.metadata_files) > 1:
            raise ArchiveError("ZIP may contain at most one CSV of image details")

        if not archive.metadata_files:
            return pd.DataFrame({DEFAULT_IMAGE_COLUMN: archive.images}, dtype=str), DEFAULT_IMAGE_COLUMN

        with archive.zip.open(archive.metadata_files[0]) as file:
            table = pd.read_csv(file, dtype=str, keep_default_na=False, encoding="utf-8")

        matches = {
            column: sum(archive.resolve(value) is not None for value in table[column])
            for column in table.columns
        }
        image_column = max(matches, key=matches.get) if matches else None

        if image_column is None or matches[image_column] == 0:
            raise ArchiveError("The CSV in the ZIP has no column naming the images")

        listed = {archive.resolve(value) for value in table[image_column]}
        unlisted = [name for name in archive.images if name not in listed]

        if unlisted:
            extra = pd.DataFrame({image_column: unlisted}, dtype=str)
            table = pd.concat([table, extra], ignore_index=True).fillna("")

        return table, image_column
