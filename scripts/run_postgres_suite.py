"""Run the complete test suite against a real temporary PostgreSQL 16 server.

Usage: python scripts/run_postgres_suite.py [pytest args...]
The pgserver package bundles PostgreSQL for local integration testing only.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pgserver

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    pg_data = tempfile.mkdtemp(prefix="omnology_pg_server_")
    data_dir = tempfile.mkdtemp(prefix="omnology_pg_app_")
    server = pgserver.get_server(pg_data)
    try:
        url = server.get_uri().replace("postgresql://", "postgresql+psycopg://")
        env = dict(
            os.environ,
            OMNILOGY_DATABASE_URL=url,
            OMNILOGY_ENV="test",
            OMNILOGY_DATA_DIR=data_dir,
            PYTHONIOENCODING="utf-8",
        )
        print(f"PostgreSQL integration target: {url.split('@')[-1]}")
        command = [sys.executable, "-m", "pytest", "-q", *sys.argv[1:]]
        return subprocess.run(command, cwd=ROOT, env=env).returncode
    finally:
        server.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
