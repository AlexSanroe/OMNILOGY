"""Portable production backup and restore for PostgreSQL + object storage.

The backup is a private ZIP containing a logical JSONL dump of every table and
every managed object. It can be restored into an empty database with
``scripts/restore_backup.py``. Passwords are hashed; the archive still contains
personal data and must be stored only in a private bucket.
"""
from __future__ import annotations

import base64
import json
import zipfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select, text

from config.settings import settings
from core.logging_config import logger
from core.storage import storage_backend
from core.storage_backends import S3StorageBackend, normalize_key, storage_usage
from core.utilities import utcnow
from core.validation import ValidationError
from database.connection import SessionLocal, engine
from database.models import Base

BACKUP_FORMAT = "omnology-backup-v1"
_INTERNAL_TABLES = {"alembic_version", "schema_meta"}


def _encode(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, datetime):
        return {"$type": "datetime", "value": value.isoformat()}
    if isinstance(value, date):
        return {"$type": "date", "value": value.isoformat()}
    if isinstance(value, Decimal):
        return {"$type": "decimal", "value": str(value)}
    if isinstance(value, (bytes, bytearray)):
        return {"$type": "bytes", "value": base64.b64encode(bytes(value)).decode("ascii")}
    return {"$type": "string", "value": str(value)}


def _decode(value):
    if isinstance(value, dict) and "$type" in value:
        kind = value["$type"]
        if kind == "datetime":
            return datetime.fromisoformat(value["value"])
        if kind == "date":
            return date.fromisoformat(value["value"])
        if kind == "decimal":
            return Decimal(value["value"])
        if kind == "bytes":
            return base64.b64decode(value["value"])
        return value.get("value")
    return value


def backup_tables() -> list:
    return [table for table in Base.metadata.sorted_tables if table.name not in _INTERNAL_TABLES]


def _database_snapshot(zip_handle: zipfile.ZipFile) -> tuple[dict, int]:
    counts: dict[str, int] = {}
    rows_written = 0
    connect_kwargs = {"isolation_level": "REPEATABLE READ"} if engine.dialect.name == "postgresql" else {}
    # `open(..., "w")` streams so large text fields do not accumulate in memory.
    with zip_handle.open("database/rows.jsonl", "w") as raw:
        with engine.connect().execution_options(**connect_kwargs) as conn:
            transaction = conn.begin()
            try:
                for table in backup_tables():
                    count = 0
                    result = conn.execute(select(table).execution_options(yield_per=500))
                    for row in result.mappings():
                        record = {"table": table.name, "row": {key: _encode(value) for key, value in row.items()}}
                        raw.write((json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
                        rows_written += 1
                        count += 1
                    counts[table.name] = count
                transaction.commit()
            except Exception:
                transaction.rollback()
                raise
    return counts, rows_written


def _write_uploads(zip_handle: zipfile.ZipFile, max_export_bytes: int) -> tuple[int, int]:
    backend = storage_backend()
    total = 0
    files = 0
    for key in backend.iter_objects():
        data = backend.get_bytes(key, max_bytes=settings.max_upload_mb * 1024 * 1024 * 4)
        total += len(data)
        if total > max_export_bytes:
            raise ValidationError(
                f"The managed files exceed the configured backup limit of {settings.max_export_mb} MB. "
                "Use the provider snapshot tools for a larger archive."
            )
        zip_handle.writestr(f"uploads/{normalize_key(key)}", data)
        files += 1
    return files, total


def create_production_backup() -> Path:
    settings.backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = utcnow().strftime("%Y%m%d_%H%M%S")
    target = settings.backup_dir / f"omnology_backup_{timestamp}.zip"
    max_export_bytes = settings.max_export_mb * 1024 * 1024
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        counts, rows = _database_snapshot(archive)
        files, file_bytes = _write_uploads(archive, max_export_bytes)
        manifest = {
            "format": BACKUP_FORMAT,
            "created_at": utcnow().isoformat(),
            "database_dialect": engine.dialect.name,
            "tables": counts,
            "rows": rows,
            "files": files,
            "file_bytes": file_bytes,
        }
        archive.writestr("database/manifest.json", json.dumps(manifest, indent=2))
        archive.writestr(
            "BACKUP_INFO.txt",
            "OMNILOGY production backup\n"
            f"Created (UTC): {utcnow().isoformat()}\n"
            "Contains a logical JSONL database dump and every managed upload.\n"
            "Restore into an EMPTY database with: python scripts/restore_backup.py --zip <file>\n"
            "This archive contains personal data. Keep it private.\n",
        )
    logger.info("Production backup created: %s rows=%s files=%s bytes=%s", target.name, rows, files, file_bytes)
    _upload_backup(target)
    _trim_backups(target)
    return target


def _upload_backup(target: Path) -> None:
    if not settings.backup_s3_bucket:
        if settings.is_production:
            raise ValidationError(
                "OMNILOGY_BACKUP_S3_BUCKET is not configured; refusing an off-platform backup."
            )
        return
    if settings.backup_s3_bucket == settings.s3_upload_bucket:
        raise ValidationError("The backup bucket must be separate from the uploads bucket.")
    backend = S3StorageBackend(bucket=settings.backup_s3_bucket, prefix="omnology-backups")
    backend.upload_file(target, target.name)
    logger.info("Production backup uploaded to private object storage: %s", target.name)
    try:
        usage = storage_usage()
    except Exception as exc:
        logger.warning("Object storage usage after backup could not be measured: %s", type(exc).__name__)
    else:
        if usage is not None and usage.used_bytes > usage.quota_bytes:
            logger.warning(
                "Object storage exceeds the application ceiling after backup: "
                "uploads=%s bytes backups=%s bytes quota=%s bytes. New uploads will be refused.",
                usage.upload_bytes,
                usage.backup_bytes,
                usage.quota_bytes,
            )


def _trim_backups(newest: Path) -> None:
    local = sorted(settings.backup_dir.glob("omnology_backup_*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in local[settings.backup_retention:]:
        old.unlink(missing_ok=True)


def restore_backup(archive_path: Path, *, allow_nonempty: bool = False) -> dict:
    """Restore a production ZIP into the database selected by current settings.

    Refuses a non-empty database unless explicitly allowed. Uploads are written
    through the configured storage backend.
    """
    from database.initialization import init_db

    archive_path = Path(archive_path)
    if not archive_path.is_file():
        raise ValidationError("The backup archive was not found.")
    with zipfile.ZipFile(archive_path) as archive:
        names = set(archive.namelist())
        if "database/rows.jsonl" not in names or "database/manifest.json" not in names:
            raise ValidationError("This is not an OMNILOGY production backup.")
        manifest = json.loads(archive.read("database/manifest.json").decode("utf-8"))
        if manifest.get("format") != BACKUP_FORMAT:
            raise ValidationError("Unsupported backup format.")
        _validated_table_map(manifest)

        init_db()
        with SessionLocal() as session:
            if not allow_nonempty:
                for table in backup_tables():
                    existing = session.scalar(select(func.count()).select_from(table)) or 0
                    if int(existing):
                        raise ValidationError(
                            "The target database is not empty. Restore requires an empty database."
                        )

        upload_count = sum(
            1 for name in names if name.startswith("uploads/") and not name.endswith("/")
        )
        expected_files = int(manifest.get("files", 0))
        if expected_files and upload_count != expected_files:
            raise ValidationError(
                f"Backup file count mismatch: manifest lists {expected_files}, "
                f"archive contains {upload_count}."
            )

        # Restore managed objects first. Database rows are written in one
        # transaction and roll back on failure, but object writes are not
        # transactional; doing them first avoids a populated database that
        # points at missing files. Re-running the restore is safe for objects
        # because keys are deterministic.
        _restore_uploads(archive, names)
        _restore_rows(archive, manifest)
        _reset_postgres_sequences()

    logger.info("Production backup restored: %s", archive_path.name)
    return manifest


def _validated_table_map(manifest: dict) -> tuple[dict, dict]:
    """Return the schema tables and manifest counts, or refuse a mismatch."""
    table_map = {table.name: table for table in backup_tables()}
    expected = manifest.get("tables", {})
    if not isinstance(expected, dict) or set(expected) != set(table_map):
        raise ValidationError(
            "The backup table set does not match this application schema. "
            "Restore with the code version that produced the archive."
        )
    return table_map, expected


def _restore_rows(archive: zipfile.ZipFile, manifest: dict) -> None:
    table_map, expected = _validated_table_map(manifest)
    restored: dict[str, int] = {name: 0 for name in table_map}
    with engine.begin() as conn:
        with archive.open("database/rows.jsonl") as raw:
            for line in raw:
                if not line.strip():
                    continue
                record = json.loads(line)
                table = table_map.get(record.get("table"))
                if table is None:
                    raise ValidationError("The backup references an unknown table.")
                row = {key: _decode(value) for key, value in record.get("row", {}).items()}
                conn.execute(table.insert().values(**row))
                restored[table.name] += 1
        for name, count in expected.items():
            if name in restored and restored[name] != count:
                raise ValidationError(f"Backup restore row count mismatch for {name}.")


def _restore_uploads(archive: zipfile.ZipFile, names: set[str]) -> None:
    backend = storage_backend()
    for name in sorted(names):
        if not name.startswith("uploads/") or name.endswith("/"):
            continue
        relative = normalize_key(name[len("uploads/"):])
        backend.put_bytes(relative, archive.read(name))


def _reset_postgres_sequences() -> None:
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        for table in backup_tables():
            if "id" not in table.c:
                continue
            conn.execute(text(
                f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {table.name}), 1), "
                f"EXISTS (SELECT 1 FROM {table.name}))"
            ))


__all__ = ["create_production_backup", "restore_backup", "backup_tables", "BACKUP_FORMAT"]
