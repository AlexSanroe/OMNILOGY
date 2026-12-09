"""End-to-end PostgreSQL backup and restore verification.

Creates a source database, writes representative records and a managed file,
builds a production backup, restores it into a separate empty database through
``scripts/restore_backup.py``, then verifies counts, file bytes and
non-empty-database protection.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

import pgserver

ROOT = Path(__file__).resolve().parent.parent


def run(env: dict, code: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code), *args],
        cwd=ROOT, env=env, capture_output=True, text=True,
    )


def run_cli(env: dict, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "scripts/restore_backup.py", *args],
        cwd=ROOT, env=env, capture_output=True, text=True,
    )


def main() -> int:
    pg_data = tempfile.mkdtemp(prefix="omnology_backup_pg_")
    server = pgserver.get_server(pg_data)
    base_url = server.get_uri().replace("postgresql://", "postgresql+psycopg://").rsplit("/", 1)[0]
    try:
        for name in ("omnology_source", "omnology_restore"):
            result = server.psql(f"CREATE DATABASE {name};")
            if "ERROR" in result:
                print(result)
                return 1

        source_data = tempfile.mkdtemp(prefix="omnology_backup_source_")
        restore_data = tempfile.mkdtemp(prefix="omnology_backup_restore_")
        pointer = Path(tempfile.mkdtemp(prefix="omnology_backup_pointer_")) / "backup.txt"

        source_code = """
            import json, sys
            from pathlib import Path
            from database.initialization import init_db
            from database.connection import SessionLocal
            from database.models import User, Repository, ResearchDocument
            from core.authentication import create_first_administrator
            from services.repository_service import create_repository
            from services.document_service import upload_document
            from core.production_backup import create_production_backup

            init_db()
            with SessionLocal() as s:
                admin = create_first_administrator(
                    s, username="backupadmin", email="backup@example.org",
                    password="Str0ng!Password#2026", confirmation="Str0ng!Password#2026",
                    full_name="Backup Administrator",
                )
                repo = create_repository(
                    s, admin, title="Backup Evidence Repository",
                    description="Representative records for restore proof.",
                    domain="Archaeology", visibility="Private", tags=["backup"],
                )
                upload_document(
                    s, repo, admin, b"Excavation layer II: carbonised grain sample 47.\\n",
                    filename="layer-two.txt", mime_type="text/plain",
                )
                s.commit()
                counts = {
                    "users": s.query(User).count(),
                    "repositories": s.query(Repository).count(),
                    "documents": s.query(ResearchDocument).count(),
                }
            archive = create_production_backup()
            Path(sys.argv[1]).write_text(str(archive), encoding="utf-8")
            print(json.dumps(counts))
        """
        source_env = dict(
            os.environ,
            OMNILOGY_DATABASE_URL=f"{base_url}/omnology_source",
            OMNILOGY_ENV="test",
            OMNILOGY_DATA_DIR=source_data,
            OMNILOGY_REQUIRE_EMAIL_VERIFICATION="false",
            PYTHONIOENCODING="utf-8",
        )
        source = run(source_env, source_code, str(pointer))
        print("SOURCE:", source.stdout.strip())
        if source.returncode != 0:
            print(source.stderr[-4000:])
            return source.returncode

        archive_path = Path(pointer.read_text(encoding="utf-8").strip())
        restore_env = dict(
            os.environ,
            OMNILOGY_DATABASE_URL=f"{base_url}/omnology_restore",
            OMNILOGY_ENV="test",
            OMNILOGY_DATA_DIR=restore_data,
            OMNILOGY_REQUIRE_EMAIL_VERIFICATION="false",
            PYTHONIOENCODING="utf-8",
        )
        restored = run_cli(restore_env, "--zip", archive_path)
        print("RESTORE CLI:", restored.stdout.strip())
        if restored.returncode != 0 or "Restore complete." not in restored.stdout:
            print(restored.stderr[-6000:])
            return restored.returncode or 1

        verify_code = """
            import hashlib, json
            from core.production_backup import restore_backup  # noqa: F401 - import config/db
            from database.connection import SessionLocal
            from database.models import User, Repository, ResearchDocument
            from services.document_service import read_document

            with SessionLocal() as s:
                user = s.query(User).one()
                repo = s.query(Repository).one()
                doc = s.query(ResearchDocument).one()
                payload = read_document(doc)
            print(json.dumps({
                "users": 1, "repositories": 1, "documents": 1,
                "document_sha256": hashlib.sha256(payload).hexdigest(),
                "document_text": payload.decode("utf-8").strip(),
                "owner": user.username,
                "repository": repo.title,
            }))
        """
        verify = run(restore_env, verify_code)
        print("VERIFY:", verify.stdout.strip())
        if verify.returncode != 0:
            print(verify.stderr[-6000:])
            return verify.returncode
        if "carbonised grain sample 47" not in verify.stdout:
            print("Restored file content did not match.")
            return 1

        second = run_cli(restore_env, "--zip", archive_path)
        if second.returncode != 2 or "not empty" not in (second.stdout + second.stderr):
            print("Non-empty restore protection failed:", second.returncode)
            print(second.stdout)
            print(second.stderr)
            return 1

        print("NONEMPTY_PROTECTION: refused")
        print("BACKUP_RESTORE_OK")
        return 0
    finally:
        server.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
