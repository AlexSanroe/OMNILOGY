"""SQLAlchemy engine and session lifecycle.

SQLite is retained for local development and the existing test suite. Production
uses PostgreSQL through psycopg 3 with TLS, pre-ping and a bounded connection
pool. Every session must be committed explicitly via ``session_scope`` so
multi-step writes roll back as a unit.
"""
from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from config.settings import settings


def _is_sqlite(url: str) -> bool:
    return url.startswith("sqlite")


def _make_engine(url: str) -> Engine:
    parsed = make_url(url)
    if parsed.get_backend_name() == "sqlite":
        connect_args = {"check_same_thread": False, "timeout": 30}
        eng = create_engine(
            url,
            connect_args=connect_args,
            pool_pre_ping=True,
            future=True,
            echo=False,
        )

        @event.listens_for(eng, "connect")
        def _sqlite_pragmas(dbapi_connection, _connection_record):  # pragma: no cover - driver callback
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA temp_store=MEMORY")
            cursor.execute("PRAGMA cache_size=-12000")  # about 12 MB
            cursor.close()

        return eng

    connect_args = {}
    if parsed.get_backend_name() == "postgresql":
        if not parsed.query.get("sslmode"):
            connect_args["sslmode"] = settings.database_ssl or "require"
        # Transaction-mode poolers (for example a Neon "-pooler" host) can move
        # a client between server sessions, which is incompatible with
        # psycopg's automatic server-side prepared statements. Disable them for
        # pooled hosts; direct connections keep the default.
        if "pooler" in (parsed.host or "").lower():
            connect_args["prepare_threshold"] = None
    return create_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_recycle=settings.db_pool_recycle,
        pool_timeout=30,
        future=True,
        echo=False,
    )


engine = _make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_session() -> Iterator[Session]:
    """FastAPI-style dependency helper retained for modular reuse/testing."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def database_health() -> dict:
    """Return a non-secret operational health snapshot."""
    started = time.perf_counter()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            version = ""
            try:
                if engine.dialect.name == "postgresql":
                    version = str(connection.execute(text("SHOW server_version")).scalar() or "")
            except Exception:
                version = ""
        return {
            "ok": True,
            "dialect": engine.dialect.name,
            "database": engine.url.database or "",
            "host": engine.url.host or "",
            "server_version": version,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "error": "",
        }
    except Exception as exc:
        return {
            "ok": False,
            "dialect": engine.dialect.name,
            "database": engine.url.database or "",
            "host": engine.url.host or "",
            "server_version": "",
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "error": type(exc).__name__,
        }
