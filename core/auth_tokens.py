"""Single-use authentication tokens stored as SHA-256 hashes."""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from config.settings import settings
from core.utilities import utcnow
from core.validation import ValidationError
from database.models import AuthToken, User

VERIFY_EMAIL = "verify_email"
RESET_PASSWORD = "reset_password"
_VALID_PURPOSES = {VERIFY_EMAIL, RESET_PASSWORD}


def _token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _expiry(purpose: str):
    now = utcnow()
    if purpose == VERIFY_EMAIL:
        return now + timedelta(hours=settings.verification_token_hours)
    if purpose == RESET_PASSWORD:
        return now + timedelta(minutes=settings.reset_token_minutes)
    raise ValidationError("Invalid token purpose.")


def issue_token(session: Session, user: User, purpose: str, *, request_ip: str = "") -> str:
    if purpose not in _VALID_PURPOSES:
        raise ValidationError("Invalid token purpose.")
    now = utcnow()
    for previous in session.scalars(select(AuthToken).where(
        AuthToken.user_id == user.id,
        AuthToken.purpose == purpose,
        AuthToken.used_at.is_(None),
    )).all():
        previous.used_at = now
    raw = secrets.token_urlsafe(32)
    session.add(AuthToken(
        user_id=user.id,
        purpose=purpose,
        token_hash=_token_hash(raw),
        expires_at=_expiry(purpose),
        request_ip=(request_ip or "")[:80] or None,
    ))
    session.flush()
    return raw


def consume_token(session: Session, raw: str, purpose: str) -> User:
    if not raw or purpose not in _VALID_PURPOSES:
        raise ValidationError("This link is invalid or has expired.")
    # Serialize concurrent uses. PostgreSQL honours FOR UPDATE; SQLite's writer
    # lock already serializes the surrounding transaction.
    token = session.scalar(select(AuthToken).where(
        AuthToken.token_hash == _token_hash(raw),
        AuthToken.purpose == purpose,
    ).with_for_update())
    now = utcnow()
    if token is None or token.used_at is not None or token.expires_at < now:
        raise ValidationError("This link is invalid or has expired.")
    token.used_at = now
    user = session.get(User, token.user_id)
    if user is None or not user.is_active:
        raise ValidationError("This link is invalid or has expired.")
    return user


def peek_token(session: Session, raw: str, purpose: str) -> bool:
    if not raw or purpose not in _VALID_PURPOSES:
        return False
    token = session.scalar(select(AuthToken.id).where(
        AuthToken.token_hash == _token_hash(raw),
        AuthToken.purpose == purpose,
        AuthToken.used_at.is_(None),
        AuthToken.expires_at >= utcnow(),
    ))
    return token is not None
