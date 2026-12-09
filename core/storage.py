"""Managed, path-safe storage for research files and local backups."""
from __future__ import annotations

import hashlib
import os
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from config.settings import MAX_UPLOAD_BYTES, settings
from core.logging_config import logger
from core.utilities import new_uuid, utcnow
from core.validation import (
    ValidationError,
    ensure_within_directory,
    validate_extension,
    validate_file_size,
)


@dataclass(frozen=True)
class StoredFile:
    original_name: str
    stored_name: str
    relative_path: str
    extension: str
    mime_type: str
    size_bytes: int
    sha256: str
    absolute_path: Path


def _read_upload(file_obj: BinaryIO | bytes, max_bytes: int) -> bytes:
    if isinstance(file_obj, bytes):
        data = file_obj
    else:
        pos = None
        try:
            pos = file_obj.tell()
        except Exception:
            pass
        data = file_obj.read(max_bytes + 1)
        if pos is not None:
            try:
                file_obj.seek(pos)
            except Exception:
                pass
    validate_file_size(len(data), max_bytes)
    return data


def _validate_signature(data: bytes, extension: str) -> None:
    if extension == "pdf" and not data.startswith(b"%PDF-"):
        raise ValidationError("The uploaded file does not look like a valid PDF.")
    if extension == "docx" and not data.startswith(b"PK"):
        raise ValidationError("The uploaded file does not look like a valid DOCX package.")
    if extension in {"png"} and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValidationError("The uploaded image is not a valid PNG file.")
    if extension in {"jpg", "jpeg"} and not data.startswith(b"\xff\xd8\xff"):
        raise ValidationError("The uploaded image is not a valid JPEG file.")
    if extension == "glb" and not data.startswith(b"glTF"):
        raise ValidationError("The uploaded file is not a valid binary glTF model.")
    if extension in {"mp4"} and b"ftyp" not in data[4:32]:
        raise ValidationError("The uploaded file is not a valid MP4 file.")


def save_file(
    file_obj: BinaryIO | bytes,
    *,
    filename: str,
    mime_type: str = "",
    repository_uuid: str,
    max_bytes: int | None = None,
) -> StoredFile:
    """Write a validated upload to a managed path using a random stored name."""
    max_bytes = max_bytes or MAX_UPLOAD_BYTES
    display_name, extension = validate_extension(filename, mime_type)
    data = _read_upload(file_obj, max_bytes)
    _validate_signature(data, extension)

    now = utcnow()
    relative_dir = Path(repository_uuid) / now.strftime("%Y") / now.strftime("%m")
    absolute_dir = settings.upload_dir / relative_dir
    absolute_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{new_uuid()}.{extension}"
    absolute_path = ensure_within_directory(settings.upload_dir, absolute_dir / stored_name)

    digest = hashlib.sha256()
    digest.update(data)
    with open(absolute_path, "wb") as handle:
        handle.write(data)

    rel = absolute_path.relative_to(settings.upload_dir).as_posix()
    return StoredFile(
        original_name=display_name,
        stored_name=stored_name,
        relative_path=rel,
        extension=extension,
        mime_type=(mime_type or "").split(";")[0] or _mime_for(extension),
        size_bytes=len(data),
        sha256=digest.hexdigest(),
        absolute_path=absolute_path,
    )


def _mime_for(extension: str) -> str:
    from config.constants import ALLOWED_EXTENSIONS

    allowed = ALLOWED_EXTENSIONS.get(extension)
    return allowed[0] if allowed else "application/octet-stream"


def resolve_stored_path(relative_path: str) -> Path:
    candidate = settings.upload_dir / Path(relative_path)
    resolved = ensure_within_directory(settings.upload_dir, candidate)
    if not resolved.exists() or not resolved.is_file():
        raise FileNotFoundError("The stored file is missing.")
    return resolved


def read_file_bytes(relative_path: str, max_bytes: int | None = None) -> bytes:
    path = resolve_stored_path(relative_path)
    if max_bytes is not None and path.stat().st_size > max_bytes:
        raise ValidationError("File is too large to display.")
    with open(path, "rb") as handle:
        return handle.read()


def delete_stored_file(relative_path: str) -> bool:
    try:
        path = resolve_stored_path(relative_path)
        path.unlink(missing_ok=True)
        return True
    except (FileNotFoundError, ValidationError, OSError) as exc:
        logger.warning("Could not remove stored file: %s", type(exc).__name__)
        return False


def copy_file_to_repository(relative_path: str, repository_uuid: str) -> tuple[str, str, int, str]:
    """Copy a stored file into another repository; returns metadata tuple."""
    source = resolve_stored_path(relative_path)
    extension = source.suffix.lstrip(".").lower()
    now = utcnow()
    rel_dir = Path(repository_uuid) / now.strftime("%Y") / now.strftime("%m")
    target_dir = settings.upload_dir / rel_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{new_uuid()}.{extension}"
    target = ensure_within_directory(settings.upload_dir, target_dir / stored_name)
    digest = hashlib.sha256()
    with open(source, "rb") as src, open(target, "wb") as dst:
        while chunk := src.read(1024 * 1024):
            dst.write(chunk)
            digest.update(chunk)
    return target.relative_to(settings.upload_dir).as_posix(), stored_name, target.stat().st_size, digest.hexdigest()


def create_backup() -> Path:
    """Create a portable ZIP containing a consistent SQLite copy and uploads."""
    timestamp = utcnow().strftime("%Y%m%d_%H%M%S")
    target = settings.backup_dir / f"omnology_backup_{timestamp}.zip"
    temp_fd, temp_name = tempfile.mkstemp(suffix=".db", dir=settings.backup_dir)
    os.close(temp_fd)
    temp_path = Path(temp_name)
    try:
        if settings.db_path.exists():
            src = sqlite3.connect(str(settings.db_path))
            dst = sqlite3.connect(str(temp_path))
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
        with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            if temp_path.exists():
                archive.write(temp_path, "database/omnology.db")
            for folder in (settings.upload_dir, settings.demo_dir):
                if not folder.exists():
                    continue
                for path in folder.rglob("*"):
                    if path.is_file() and path.stat().st_size <= 500 * 1024 * 1024:
                        archive.write(path, path.relative_to(settings.data_dir).as_posix())
            archive.writestr(
                "BACKUP_INFO.txt",
                "OMNILOGY local backup\n"
                f"Created (UTC): {utcnow().isoformat()}\n"
                "Contains the SQLite database and managed uploads.\n"
                "Restore instructions: stop the app, replace data/database/omnology.db and data/uploads, then restart.\n",
            )
        _trim_backups()
        return target
    finally:
        temp_path.unlink(missing_ok=True)


def _trim_backups() -> None:
    backups = sorted(settings.backup_dir.glob("omnology_backup_*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in backups[settings.backup_retention:]:
        try:
            old.unlink()
        except OSError:
            pass


def list_backups() -> list[Path]:
    return sorted(settings.backup_dir.glob("omnology_backup_*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
