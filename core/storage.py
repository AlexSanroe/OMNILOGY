"""Managed, path-safe storage for research files and local backups.

Files are addressed by relative POSIX keys. A local backend is used for
development; a private Supabase Storage S3-compatible backend is used in
production. Permission checks always happen before these functions are called
by services.
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Iterator

from config.settings import MAX_UPLOAD_BYTES, settings
from core.logging_config import logger
from core.storage_backends import (
    LocalStorageBackend,
    ensure_storage_capacity,
    normalize_key,
    storage_backend,
)
from core.utilities import new_uuid, utcnow
from core.validation import (
    ValidationError,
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
    absolute_path: Path | None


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
    """Write a validated upload to a managed key using a random stored name."""
    max_bytes = max_bytes or MAX_UPLOAD_BYTES
    display_name, extension = validate_extension(filename, mime_type)
    data = _read_upload(file_obj, max_bytes)
    _validate_signature(data, extension)

    now = utcnow()
    stored_name = f"{new_uuid()}.{extension}"
    relative_path = normalize_key(
        f"{repository_uuid}/{now.strftime('%Y')}/{now.strftime('%m')}/{stored_name}"
    )
    backend = storage_backend()
    ensure_storage_capacity(len(data), backend=backend)
    backend.put_bytes(relative_path, data)

    absolute_path = backend.local_path(relative_path) if isinstance(backend, LocalStorageBackend) else None
    return StoredFile(
        original_name=display_name,
        stored_name=stored_name,
        relative_path=relative_path,
        extension=extension,
        mime_type=(mime_type or "").split(";")[0] or _mime_for(extension),
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        absolute_path=absolute_path,
    )


def _mime_for(extension: str) -> str:
    from config.constants import ALLOWED_EXTENSIONS

    allowed = ALLOWED_EXTENSIONS.get(extension)
    return allowed[0] if allowed else "application/octet-stream"


def resolve_stored_path(relative_path: str) -> Path:
    """Return a local path. Only valid for the local backend; see local_copy."""
    return storage_backend().local_path(relative_path)


@contextlib.contextmanager
def local_copy(relative_path: str) -> Iterator[Path]:
    """Yield a temporary local path for extraction/preview, then clean up.

    Local files are yielded in place. S3 objects are downloaded to a private
    application temp directory and deleted immediately after use.
    """
    backend = storage_backend()
    if hasattr(backend, "local_copy"):
        with backend.local_copy(relative_path) as path:
            yield path
    else:
        yield backend.local_path(relative_path)


def read_file_bytes(relative_path: str, max_bytes: int | None = None) -> bytes:
    return storage_backend().get_bytes(relative_path, max_bytes=max_bytes)


def delete_stored_file(relative_path: str) -> bool:
    try:
        return storage_backend().delete(relative_path)
    except (FileNotFoundError, ValidationError, OSError) as exc:
        logger.warning("Could not remove stored file: %s", type(exc).__name__)
        return False


def copy_file_to_repository(relative_path: str, repository_uuid: str) -> tuple[str, str, int, str]:
    """Copy a stored file into another repository; returns metadata tuple."""
    extension = Path(normalize_key(relative_path)).suffix.lstrip(".").lower()
    now = utcnow()
    stored_name = f"{new_uuid()}.{extension}"
    target_key = normalize_key(
        f"{repository_uuid}/{now.strftime('%Y')}/{now.strftime('%m')}/{stored_name}"
    )
    backend = storage_backend()
    ensure_storage_capacity(backend.size(relative_path), backend=backend)
    size, digest = backend.copy(relative_path, target_key)
    return target_key, stored_name, size, digest


def create_backup() -> Path:
    """Create a portable ZIP for local use, or a production logical backup."""
    if settings.is_postgres or settings.storage_backend != "local":
        from core.production_backup import create_production_backup
        return create_production_backup()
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
