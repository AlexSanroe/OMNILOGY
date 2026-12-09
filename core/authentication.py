"""Authentication, password security and Streamlit session lifecycle."""
from __future__ import annotations

from datetime import timedelta

import bcrypt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config.settings import settings
from core.logging_config import logger
from core.utilities import utcnow
from core.validation import (
    ValidationError,
    normalize_email,
    normalize_username,
    validate_email,
    validate_password,
    validate_username,
)
from database.connection import SessionLocal
from database.models import User, UserProfile


def hash_password(password: str) -> str:
    validate_password(password)
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def users_exist(session: Session) -> bool:
    return bool(session.scalar(select(func.count()).select_from(User)))


def get_user_by_username(session: Session, username: str) -> User | None:
    return session.scalar(select(User).where(func.lower(User.username) == normalize_username(username).lower()))


def get_user_by_email(session: Session, email: str) -> User | None:
    return session.scalar(select(User).where(func.lower(User.email) == normalize_email(email)))


def register_user(
    session: Session,
    *,
    username: str,
    email: str,
    password: str,
    confirmation: str,
    full_name: str,
    role: str = "researcher",
) -> User:
    username = validate_username(username)
    email = validate_email(email)
    validate_password(password, confirmation)
    if role not in {"researcher", "contributor"}:
        raise ValidationError("Public registration can only create researcher accounts.")
    if get_user_by_username(session, username):
        raise ValidationError("That username is already in use.")
    if get_user_by_email(session, email):
        raise ValidationError("That email address is already registered.")
    user = User(
        username=username,
        email=email,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
    )
    session.add(user)
    session.flush()
    session.add(UserProfile(user_id=user.id, full_name=(full_name or username).strip()))
    session.flush()
    logger.info("New account registered: user_id=%s role=%s", user.id, user.role)
    return user


def create_first_administrator(
    session: Session,
    *,
    username: str,
    email: str,
    password: str,
    confirmation: str,
    full_name: str,
) -> User:
    """Only callable while the users table is empty."""
    if users_exist(session):
        raise ValidationError("First-run setup has already been completed.")
    if not 3 <= len(username.strip()) <= 32:
        raise ValidationError("Username must be 3–32 characters.")
    username = normalize_username(username)
    if not username.replace("_", "").isalnum() or not username[0].isalpha():
        raise ValidationError("Username may contain letters, numbers and underscores, and must start with a letter.")
    email = validate_email(email)
    validate_password(password, confirmation)
    user = User(
        username=username,
        email=email,
        password_hash=hash_password(password),
        role="administrator",
        is_active=True,
    )
    session.add(user)
    session.flush()
    session.add(UserProfile(user_id=user.id, full_name=(full_name or "Administrator").strip()))
    session.flush()
    logger.info("First administrator created: user_id=%s", user.id)
    return user


def authenticate(session: Session, identity: str, password: str) -> User | None:
    identity = (identity or "").strip()
    if not identity or not password:
        return None
    user = get_user_by_username(session, identity) or get_user_by_email(session, identity)
    if user is None or not user.is_active:
        # Perform a dummy hash check to reduce trivial username enumeration timing.
        verify_password(password, "$2b$12$C6UzMDM.H6dfI/f/IKcEeO7ZH5WJ1YQ8p7mBb8oR0V5x9r1M4Q7R2")
        return None
    if not verify_password(password, user.password_hash):
        return None
    user.last_login_at = utcnow()
    return user


def change_password(session: Session, user: User, current_password: str, new_password: str, confirmation: str) -> None:
    db_user = session.get(User, user.id)
    if db_user is None:
        raise ValidationError("The account could not be found.")
    if not verify_password(current_password, db_user.password_hash):
        raise ValidationError("The current password is incorrect.")
    validate_password(new_password, confirmation)
    db_user.password_hash = hash_password(new_password)
    db_user.updated_at = utcnow()
    session.flush()


# ---------------------------------------------------------------------------
# Streamlit session management
# ---------------------------------------------------------------------------

def start_session(user: User) -> None:
    import streamlit as st

    st.session_state["auth_user_id"] = user.id
    st.session_state["auth_username"] = user.username
    st.session_state["auth_role"] = user.role
    st.session_state["auth_issued_at"] = utcnow().isoformat()
    st.session_state["auth_last_seen"] = utcnow().isoformat()


def end_session() -> None:
    import streamlit as st

    for key in list(st.session_state.keys()):
        if key.startswith("auth_"):
            st.session_state.pop(key, None)
    st.session_state.pop("current_user", None)


def get_current_user() -> User | None:
    """Return a fresh user row, enforcing the idle session timeout."""
    import streamlit as st

    user_id = st.session_state.get("auth_user_id")
    if not user_id:
        return None
    last_seen_raw = st.session_state.get("auth_last_seen")
    now = utcnow()
    if last_seen_raw:
        try:
            from datetime import datetime
            last_seen = datetime.fromisoformat(last_seen_raw)
            if now - last_seen > timedelta(minutes=settings.session_timeout_minutes):
                end_session()
                st.warning("Your session expired after a period of inactivity. Please sign in again.")
                return None
        except ValueError:
            pass
    with SessionLocal() as session:
        user = session.get(User, user_id)
        if user is None or not user.is_active:
            end_session()
            return None
        session.expunge(user)
    st.session_state["auth_last_seen"] = now.isoformat()
    st.session_state["auth_role"] = user.role
    return user


def audit(action: str, *, user_id: int | None = None, entity_type: str = "",
          entity_id: int | None = None, details: str = "") -> None:
    """Best-effort audit log; never breaks the user workflow or logs secrets."""
    from database.models import ActivityLog

    try:
        with SessionLocal() as session:
            session.add(ActivityLog(
                user_id=user_id,
                action=action[:80],
                entity_type=entity_type[:60],
                entity_id=entity_id,
                details=details[:1000],
            ))
            session.commit()
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Audit log write failed: %s", type(exc).__name__)
