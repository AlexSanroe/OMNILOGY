"""PostgreSQL concurrency guarantees that SQLite cannot prove.

These tests are skipped on the local SQLite suite and run in
``scripts/run_postgres_suite.py``. They use independent sessions/connections,
as separate Streamlit user requests would.
"""
from __future__ import annotations

import threading

import pytest
from sqlalchemy import func, select

from config.settings import settings
from core.auth_tokens import VERIFY_EMAIL, issue_token
from core.authentication import confirm_email_verification, register_user
from core.rate_limit import login_is_locked, record_login_failure
from database.connection import SessionLocal
from database.models import AuthToken, LoginAttempt, User
from support import PASSWORD

pytestmark = pytest.mark.skipif(
    not settings.is_postgres,
    reason="PostgreSQL-only concurrency test; run scripts/run_postgres_suite.py",
)


def _run_in_parallel(worker, count: int) -> list[BaseException]:
    barrier = threading.Barrier(count)
    errors: list[BaseException] = []

    def wrapped(index: int) -> None:
        try:
            barrier.wait(timeout=20)
            worker(index)
        except BaseException as exc:  # collected and asserted by the caller
            errors.append(exc)

    threads = [threading.Thread(target=wrapped, args=(index,)) for index in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return errors


def test_concurrent_registration_creates_one_account_per_request():
    def register(index: int) -> None:
        with SessionLocal() as session:
            register_user(
                session,
                username=f"parallel_{index}",
                email=f"parallel_{index}@example.org",
                password=PASSWORD,
                confirmation=PASSWORD,
                full_name=f"Parallel Researcher {index}",
            )
            session.commit()

    errors = _run_in_parallel(register, 4)
    assert errors == []
    with SessionLocal() as session:
        assert session.scalar(select(func.count()).select_from(User)) == 4


def test_concurrent_verification_token_use_succeeds_exactly_once():
    with SessionLocal() as session:
        user = register_user(
            session,
            username="token_race",
            email="token_race@example.org",
            password=PASSWORD,
            confirmation=PASSWORD,
            full_name="Token Race",
        )
        user.email_verified = False
        raw = issue_token(session, user, VERIFY_EMAIL)
        session.commit()
        token_id = session.scalar(select(AuthToken.id).where(AuthToken.purpose == VERIFY_EMAIL))

    outcomes: list[str] = []
    lock = threading.Lock()

    def claim(_index: int) -> None:
        with SessionLocal() as session:
            try:
                confirm_email_verification(session, raw)
                session.commit()
                result = "verified"
            except Exception:
                session.rollback()
                result = "rejected"
        with lock:
            outcomes.append(result)

    errors = _run_in_parallel(claim, 2)
    assert errors == []
    assert sorted(outcomes) == ["rejected", "verified"]
    with SessionLocal() as session:
        token = session.get(AuthToken, token_id)
        assert token.used_at is not None


def test_concurrent_login_failures_are_recorded_and_lock_the_account():
    identity = "parallel_locked"

    def fail(index: int) -> None:
        with SessionLocal() as session:
            record_login_failure(session, identity, f"203.0.113.{index + 1}")
            session.commit()

    errors = _run_in_parallel(fail, settings.login_max_attempts)
    assert errors == []
    with SessionLocal() as session:
        assert session.scalar(select(func.count()).select_from(LoginAttempt)) >= settings.login_max_attempts
        assert login_is_locked(session, identity) is True
