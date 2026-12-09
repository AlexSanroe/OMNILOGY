"""Persistent abuse-prevention limits for authentication endpoints.

Streamlit sessions share one process but may span multiple workers or restarts,
so counters live in PostgreSQL/SQLite rather than process memory. Limits are
applied per account identity and, when the hosting proxy exposes a client IP,
per source address. With no IP exposure the platform still limits per account;
this limitation is documented in SECURITY.md.
"""
from __future__ import annotations

import hashlib
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from config.settings import settings
from core.utilities import utcnow
from database.models import LoginAttempt


def client_ip() -> str:
    try:
        import streamlit as st

        headers = st.context.headers
        for header in ("CF-Connecting-IP", "X-Real-Ip", "X-Forwarded-For"):
            value = headers.get(header)
            if value:
                return str(value).split(",")[0].strip()[:80]
    except Exception:
        pass
    return ""


def _identity_hash(identity: str) -> str:
    return hashlib.sha256((identity or "").strip().lower().encode("utf-8")).hexdigest()


def _record(session: Session, key: str, *, successful: bool, ip: str = "") -> None:
    session.add(LoginAttempt(
        identity_hash=_identity_hash(key),
        ip_address=(ip or "")[:80] or None,
        successful=successful,
    ))
    session.flush()


def _count(session: Session, key: str, *, since, successful: bool | None = False) -> int:
    stmt = select(func.count()).select_from(LoginAttempt).where(
        LoginAttempt.identity_hash == _identity_hash(key),
        LoginAttempt.attempted_at >= since,
    )
    if successful is not None:
        stmt = stmt.where(LoginAttempt.successful.is_(successful))
    return int(session.scalar(stmt) or 0)


def record_login_failure(session: Session, identity: str, ip: str = "") -> None:
    _record(session, f"login:{identity}", successful=False, ip=ip)
    if ip:
        _record(session, f"login-ip:{ip}", successful=False, ip=ip)


def clear_login_failures(session: Session, identity: str, ip: str = "") -> None:
    session.execute(delete(LoginAttempt).where(
        LoginAttempt.identity_hash == _identity_hash(f"login:{identity}"),
        LoginAttempt.successful.is_(False),
    ))
    if ip:
        session.execute(delete(LoginAttempt).where(
            LoginAttempt.identity_hash == _identity_hash(f"login-ip:{ip}"),
            LoginAttempt.successful.is_(False),
        ))
    session.flush()


def login_is_locked(session: Session, identity: str, ip: str = "") -> bool:
    now = utcnow()
    window_start = now - timedelta(minutes=settings.login_window_minutes)
    identity_failures = _count(session, f"login:{identity}", since=window_start)
    if identity_failures >= settings.login_max_attempts:
        last = session.scalar(select(func.max(LoginAttempt.attempted_at)).where(
            LoginAttempt.identity_hash == _identity_hash(f"login:{identity}"),
            LoginAttempt.successful.is_(False),
        ))
        if last and now - last < timedelta(minutes=settings.login_lockout_minutes):
            return True
    if ip:
        ip_failures = _count(session, f"login-ip:{ip}", since=window_start)
        if ip_failures >= settings.login_max_attempts * 10:
            return True
    return False


def allow_registration(session: Session, ip: str = "") -> bool:
    if not ip:
        return True
    window_start = utcnow() - timedelta(hours=1)
    return _count(session, f"registration-ip:{ip}", since=window_start, successful=None) < settings.registration_max_per_hour


def record_registration(session: Session, ip: str = "") -> None:
    if ip:
        _record(session, f"registration-ip:{ip}", successful=True, ip=ip)


def allow_password_reset_request(session: Session, identity: str, ip: str = "") -> bool:
    window_start = utcnow() - timedelta(hours=1)
    if _count(session, f"reset:{identity}", since=window_start, successful=None) >= 3:
        return False
    if ip and _count(session, f"reset-ip:{ip}", since=window_start, successful=None) >= settings.registration_max_per_hour:
        return False
    return True


def record_password_reset_request(session: Session, identity: str, ip: str = "") -> None:
    _record(session, f"reset:{identity}", successful=True, ip=ip)
    if ip:
        _record(session, f"reset-ip:{ip}", successful=True, ip=ip)


def allow_verification_resend(session: Session, identity: str, ip: str = "") -> bool:
    window_start = utcnow() - timedelta(hours=1)
    if _count(session, f"verify:{identity}", since=window_start, successful=None) >= 3:
        return False
    if ip and _count(session, f"verify-ip:{ip}", since=window_start, successful=None) >= settings.registration_max_per_hour:
        return False
    return True


def record_verification_resend(session: Session, identity: str, ip: str = "") -> None:
    _record(session, f"verify:{identity}", successful=True, ip=ip)
    if ip:
        _record(session, f"verify-ip:{ip}", successful=True, ip=ip)
