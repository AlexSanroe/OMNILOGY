"""Pytest configuration: every test runs against an isolated temporary data directory."""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

_TEST_DATA_DIR = Path(tempfile.mkdtemp(prefix="omnology_tests_"))
os.environ["OMNILOGY_DATA_DIR"] = str(_TEST_DATA_DIR)
os.environ.setdefault("OMNILOGY_ENV", "test")
# Unit tests must never inherit live object-storage settings from a developer's
# .env. S3 behaviour is exercised explicitly through the moto-backed fixture,
# and backup tests must not upload archives to a real bucket.
os.environ["OMNILOGY_STORAGE_BACKEND"] = "local"
for _s3_key in (
    "OMNILOGY_S3_ENDPOINT_URL",
    "OMNILOGY_S3_REGION",
    "OMNILOGY_S3_ACCESS_KEY_ID",
    "OMNILOGY_S3_SECRET_ACCESS_KEY",
    "OMNILOGY_S3_UPLOAD_BUCKET",
    "OMNILOGY_BACKUP_S3_BUCKET",
):
    os.environ[_s3_key] = ""

import pytest

from config.settings import settings
from database.connection import SessionLocal, engine
from database.initialization import init_db
from database.models import Base
from support import make_user


def _clear_uploads() -> None:
    for folder in (settings.upload_dir, settings.processed_dir):
        if folder.exists():
            for path in folder.iterdir():
                if path.is_dir():
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    path.unlink(missing_ok=True)


@pytest.fixture(autouse=True)
def fresh_database():
    Base.metadata.drop_all(engine)
    init_db(force=True)
    _clear_uploads()
    yield
    _clear_uploads()


@pytest.fixture
def session():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    finally:
        db.close()


@pytest.fixture
def user(session):
    return make_user(session, "researcher_one")


@pytest.fixture
def other_user(session):
    return make_user(session, "researcher_two", full_name="Researcher Two")


@pytest.fixture
def user_factory(session):
    created = 0

    def _factory(username: str | None = None, role: str = "researcher", full_name: str = ""):
        nonlocal created
        created += 1
        name = username or f"researcher_{created}"
        return make_user(
            session, name, role=role,
            full_name=full_name or name.replace("_", " ").title(),
        )

    return _factory
