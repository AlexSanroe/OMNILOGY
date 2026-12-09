"""Safe, idempotent schema initialization and lightweight migrations.

Version 1 is the initial schema. Future releases add an explicit migration
function and bump ``SCHEMA_VERSION`` rather than dropping the database.
"""
from __future__ import annotations

import threading

from sqlalchemy import inspect, text

from database.connection import SessionLocal, engine
from database.models import Base, SchemaMeta
from core.logging_config import logger

SCHEMA_VERSION = 1
_init_lock = threading.Lock()
_initialized = False


def _current_version() -> int:
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT value FROM schema_meta WHERE key='schema_version'")).first()
            return int(row[0]) if row else 0
    except Exception:
        return 0


def init_db(force: bool = False) -> None:
    global _initialized
    with _init_lock:
        if _initialized and not force:
            return
        Base.metadata.create_all(engine)
        with SessionLocal() as session:
            row = session.get(SchemaMeta, "schema_version")
            if row is None:
                session.add(SchemaMeta(key="schema_version", value=str(SCHEMA_VERSION)))
            elif int(row.value) < SCHEMA_VERSION:
                # No destructive migration is performed. This is the hook for future upgrades.
                logger.info("Schema upgrade from %s to %s", row.value, SCHEMA_VERSION)
                row.value = str(SCHEMA_VERSION)
            session.commit()
        _initialized = True
        logger.info("OMNILOGY database ready at %s", engine.url.database)


def database_status() -> dict:
    inspector = inspect(engine)
    tables = sorted(inspector.get_table_names())
    return {
        "schema_version": _current_version(),
        "table_count": len(tables),
        "tables": tables,
        "database": str(engine.url.database),
    }
