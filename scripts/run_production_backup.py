"""Create and upload a production logical backup outside the web process.

This is the entry point for a scheduled GitHub Actions backup (or an operator's
machine). It uses exactly the same backup code as the Settings button, so the
archive format and restore script are identical.

Required environment (normally GitHub Actions secrets):
    OMNILOGY_ENV=production
    OMNILOGY_DATABASE_URL=postgresql://...
    OMNILOGY_DATABASE_SSL=require
    OMNILOGY_STORAGE_BACKEND=s3
    OMNILOGY_S3_ENDPOINT_URL / REGION / ACCESS_KEY_ID / SECRET_ACCESS_KEY
    OMNILOGY_S3_UPLOAD_BUCKET
    OMNILOGY_BACKUP_S3_BUCKET
    OMNILOGY_SECRET_KEY, OMNILOGY_PUBLIC_BASE_URL, SMTP and setup token

Only the backup bucket receives the archive; no uploads bucket object is made
public. The local copy is kept in OMNILOGY_DATA_DIR/backups for the job's
ephemeral lifetime.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import zipfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database-url", default="", help="Override OMNILOGY_DATABASE_URL.")
    parser.add_argument("--data-dir", default="", help="Override OMNILOGY_DATA_DIR.")
    args = parser.parse_args(argv)
    if args.database_url:
        os.environ["OMNILOGY_DATABASE_URL"] = args.database_url
    if args.data_dir:
        os.environ["OMNILOGY_DATA_DIR"] = args.data_dir

    from config.settings import settings
    from core.production_backup import create_production_backup
    from core.validation import ValidationError
    from database.initialization import init_db

    if settings.is_production and settings.production_issues():
        print("Refusing backup: production configuration is incomplete.", file=sys.stderr)
        for issue in settings.production_issues():
            print(f"  - {issue}", file=sys.stderr)
        return 2
    if not settings.backup_s3_bucket:
        print("Refusing backup: OMNILOGY_BACKUP_S3_BUCKET is not configured.", file=sys.stderr)
        return 2

    try:
        init_db()
        archive = create_production_backup()
    except ValidationError as exc:
        print(f"Backup failed: {exc}", file=sys.stderr)
        return 1

    with zipfile.ZipFile(archive) as handle:
        manifest = json.loads(handle.read("database/manifest.json").decode("utf-8"))
    print(json.dumps({
        "archive": archive.name,
        "bytes": archive.stat().st_size,
        "rows": manifest.get("rows"),
        "files": manifest.get("files"),
        "created_at": manifest.get("created_at"),
        "uploaded_to": f"s3://{settings.backup_s3_bucket}/omnology-backups/{archive.name}",
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
