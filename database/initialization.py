"""Safe, idempotent schema initialization and migration entry points.

SQLite development databases are created with SQLAlchemy metadata plus small
idempotent column additions. PostgreSQL uses Alembic migrations under an
advisory lock so concurrent Streamlit starts cannot race the schema.
"""
from __future__ import annotations

import threading

from sqlalchemy import inspect, text

from config.settings import BASE_DIR, settings
from core.logging_config import logger
from database.connection import SessionLocal, engine
from database.models import Base, SchemaMeta

SCHEMA_VERSION = 2
_init_lock = threading.Lock()
_initialized = False


def _current_version() -> int:
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT value FROM schema_meta WHERE key='schema_version'")).first()
            return int(row[0]) if row else 0
    except Exception:
        return 0


def _upgrade_sqlite_columns() -> None:
    """Add columns introduced after the original local schema, non-destructively."""
    inspector = inspect(engine)
    if "users" not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns("users")}
    additions = {
        "email_verified": "ALTER TABLE users ADD COLUMN email_verified BOOLEAN NOT NULL DEFAULT 0",
        "session_version": "ALTER TABLE users ADD COLUMN session_version INTEGER NOT NULL DEFAULT 1",
    }
    with engine.begin() as conn:
        for column, statement in additions.items():
            if column not in existing:
                conn.execute(text(statement))
                logger.info("SQLite schema upgrade: added users.%s", column)
        conn.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_username_lower ON users (lower(username))"
        ))
        conn.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email_lower ON users (lower(email))"
        ))


def _run_postgres_migrations() -> None:
    """Run Alembic under a transaction-scoped advisory lock.

    The lock connection is passed to Alembic, so the lock, DDL and version
    update share one PostgreSQL transaction. Unlike a session-level advisory
    lock, this remains correct through a transaction-mode pooler (Neon's
    ``-pooler`` endpoint): the pooler keeps a server connection pinned for the
    duration of the transaction.
    """
    from alembic import command
    from alembic.config import Config

    config = Config(str(BASE_DIR / "alembic.ini"))
    with engine.begin() as connection:
        connection.execute(text("SELECT pg_advisory_xact_lock(hashtext('omnology_schema_migrations'))"))
        tables = set(inspect(connection).get_table_names())
        if "users" not in tables and "alembic_version" in tables:
            # A test reset or interrupted first deployment dropped the schema
            # but left Alembic's bookkeeping table. Remove it so the baseline
            # is rebuilt.
            connection.execute(text("DROP TABLE alembic_version"))
            tables.discard("alembic_version")

        config.attributes["connection"] = connection
        if "alembic_version" not in tables and tables:
            # An unversioned schema is only adopted when it is exactly the
            # current application schema. Otherwise refuse instead of silently
            # stamping an older/partial database that is missing tables or
            # columns.
            expected_tables = {table.name for table in Base.metadata.sorted_tables}
            if "users" not in tables or tables != expected_tables:
                raise RuntimeError(
                    "Existing PostgreSQL schema has no Alembic history and does not match "
                    "the current schema. Restore into a fresh database or baseline it manually."
                )
            command.stamp(config, "head")
        command.upgrade(config, "head")


def init_db(force: bool = False) -> None:
    global _initialized
    with _init_lock:
        if _initialized and not force:
            return
        if engine.dialect.name == "sqlite":
            Base.metadata.create_all(engine)
            _upgrade_sqlite_columns()
        else:
            _run_postgres_migrations()
        with SessionLocal() as session:
            row = session.get(SchemaMeta, "schema_version")
            if row is None:
                session.add(SchemaMeta(key="schema_version", value=str(SCHEMA_VERSION)))
            elif int(row.value) < SCHEMA_VERSION:
                logger.info("Schema upgrade from %s to %s", row.value, SCHEMA_VERSION)
                row.value = str(SCHEMA_VERSION)
            session.commit()
        _initialized = True
        logger.info("OMNILOGY database ready: dialect=%s database=%s",
                    engine.dialect.name, engine.url.database)


def database_status() -> dict:
    inspector = inspect(engine)
    tables = sorted(inspector.get_table_names())
    return {
        "schema_version": _current_version(),
        "table_count": len(tables),
        "tables": tables,
        "database": str(engine.url.database),
        "dialect": engine.dialect.name,
        "production_issues": settings.production_issues() if settings.is_production else [],
    }
