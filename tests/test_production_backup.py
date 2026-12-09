"""Logical production backup contents (restore is covered by the PostgreSQL runner)."""
from __future__ import annotations

import json
import zipfile

import pytest

from core.production_backup import BACKUP_FORMAT, create_production_backup, restore_backup
from core.validation import ValidationError
from support import make_repository, make_user


def test_production_backup_contains_rows_and_managed_files(session):
    user = make_user(session, "backup_prod_user")
    make_repository(session, user, title="Production Backup Repository")
    from core.storage import save_file
    save_file(b"managed backup payload\n", filename="evidence.txt", repository_uuid="backup-test")
    session.commit()

    archive_path = create_production_backup()
    assert archive_path.is_file()
    with zipfile.ZipFile(archive_path) as archive:
        names = set(archive.namelist())
        assert "database/rows.jsonl" in names
        assert "database/manifest.json" in names
        manifest = json.loads(archive.read("database/manifest.json"))
        assert manifest["format"] == "omnology-backup-v1"
        assert manifest["tables"]["users"] >= 1
        assert manifest["tables"]["repositories"] >= 1
        assert manifest["files"] >= 1
        rows = archive.read("database/rows.jsonl").decode("utf-8").splitlines()
        assert any('"table":"users"' in line for line in rows)
        assert any('"table":"repositories"' in line for line in rows)
        assert any(name.startswith("uploads/backup-test/") for name in names)


def test_restore_refuses_a_backup_with_a_mismatched_table_set(tmp_path):
    archive_path = tmp_path / "mismatched.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr(
            "database/manifest.json",
            json.dumps({"format": BACKUP_FORMAT, "tables": {"users": 0}, "files": 0}),
        )
        archive.writestr("database/rows.jsonl", "")
    with pytest.raises(ValidationError, match="table set"):
        restore_backup(archive_path)
