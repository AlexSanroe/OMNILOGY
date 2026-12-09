"""Restore an OMNILOGY production backup into an empty database.

Usage:
    python scripts/restore_backup.py --zip data/backups/omnology_backup_YYYYMMDD_HHMMSS.zip

The database, object-storage and data-directory settings come from the current
environment/.env, or can be overridden with the arguments below. Restore always
targets the configured storage backend, so a Supabase deployment needs its
normal OMNILOGY_S3_* variables set.

The target database must be empty. ``--allow-nonempty`` exists only for a
deliberate disaster-recovery merge into a database whose rows were already
verified as disposable; it is not a normal upgrade path.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--zip", required=True, dest="archive", help="Path to the production backup ZIP.")
    parser.add_argument("--database-url", default="", help="Override OMNILOGY_DATABASE_URL for this restore.")
    parser.add_argument("--data-dir", default="", help="Override OMNILOGY_DATA_DIR for this restore.")
    parser.add_argument(
        "--allow-nonempty",
        action="store_true",
        help="Allow restoring into a non-empty database (disaster recovery only).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    # Settings are frozen at import time, so overrides must be applied first.
    if args.database_url:
        os.environ["OMNILOGY_DATABASE_URL"] = args.database_url
    if args.data_dir:
        os.environ["OMNILOGY_DATA_DIR"] = args.data_dir

    from config.settings import settings
    from core.production_backup import restore_backup
    from core.validation import ValidationError

    archive = Path(args.archive).expanduser().resolve()
    print(f"Target database : {settings.database_url.split('@')[-1]}")
    print(f"Storage backend : {settings.storage_backend}")
    print(f"Archive         : {archive}")
    if settings.is_production and settings.production_issues():
        print("Refusing restore: production configuration is incomplete.", file=sys.stderr)
        for issue in settings.production_issues():
            print(f"  - {issue}", file=sys.stderr)
        return 2

    try:
        manifest = restore_backup(archive, allow_nonempty=args.allow_nonempty)
    except ValidationError as exc:
        print(f"Restore refused: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # never print credentials or a full traceback
        print(f"Restore failed: {type(exc).__name__}", file=sys.stderr)
        return 1

    print("Restore complete.")
    print(json.dumps(
        {
            "created_at": manifest.get("created_at"),
            "rows": manifest.get("rows"),
            "files": manifest.get("files"),
            "tables": manifest.get("tables"),
        },
        indent=2,
    ))
    print("Next: start the app, verify sign-in, open a restored document and create a test backup.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
