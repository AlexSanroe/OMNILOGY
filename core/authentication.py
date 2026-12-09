"""Authentication, account lifecycle, password security and sessions."""
from __future__ import annotations

import secrets
from datetime import timedelta

import bcrypt
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from config.settings import settings
from core.auth_tokens import RESET_PASSWORD, VERIFY_EMAIL, consume_token, issue_token
from core.email_service import send_password_reset_email, send_verification_email
from core.logging_config import logger
from core.rate_limit import (
    allow_password_reset_request,
    allow_verification_resend,
    record_password_reset_request,
    record_verification_resend,
)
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
from database.models import (
    AuthToken,
    Bookmark,
    Notification,
    OrganizationMember,
    User,
    UserProfile,
)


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
        email_verified=not settings.require_email_verification,
    )
    session.add(user)
    session.flush()
    session.add(UserProfile(user_id=user.id, full_name=(full_name or username).strip()))
    session.flush()
    logger.info("New account registered: user_id=%s role=%s verified=%s",
                user.id, user.role, user.email_verified)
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
        email_verified=True,
    )
    session.add(user)
    session.flush()
    session.add(UserProfile(user_id=user.id, full_name=(full_name or "Administrator").strip()))
    session.flush()
    logger.info("First administrator created: user_id=%s", user.id)
    return user


def authenticate_with_status(session: Session, identity: str, password: str) -> tuple[User | None, str]:
    """Return (user, status) where status is ok, invalid or unverified."""
    identity = (identity or "").strip()
    if not identity or not password:
        return None, "invalid"
    user = get_user_by_username(session, identity) or get_user_by_email(session, identity)
    if user is None or not user.is_active:
        # Perform a dummy hash check to reduce trivial username enumeration timing.
        verify_password(password, "$2b$12$C6UzMDM.H6dfI/f/IKcEeO7ZH5WJ1YQ8p7mBb8oR0V5x9r1M4Q7R2")
        return None, "invalid"
    if not verify_password(password, user.password_hash):
        return None, "invalid"
    if settings.require_email_verification and not user.email_verified:
        return None, "unverified"
    user.last_login_at = utcnow()
    return user, "ok"


def authenticate(session: Session, identity: str, password: str) -> User | None:
    user, _status = authenticate_with_status(session, identity, password)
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
    db_user.session_version = (db_user.session_version or 1) + 1
    session.flush()


# ---------------------------------------------------------------------------
# Email verification and password reset
# ---------------------------------------------------------------------------

def request_email_verification(session: Session, email: str, *, request_ip: str = "") -> bool:
    """Issue and send a verification link. Unknown accounts are silently ignored."""
    try:
        email = validate_email(email)
    except ValidationError:
        return False
    user = get_user_by_email(session, email)
    if user is None or not user.is_active or user.email_verified:
        return False
    if not allow_verification_resend(session, email, request_ip):
        return False
    raw = issue_token(session, user, VERIFY_EMAIL, request_ip=request_ip)
    send_verification_email(recipient=user.email, username=user.username, token=raw)
    record_verification_resend(session, email, request_ip)
    logger.info("Verification email issued for user_id=%s", user.id)
    return True


def confirm_email_verification(session: Session, raw_token: str) -> User:
    user = consume_token(session, raw_token, VERIFY_EMAIL)
    user.email_verified = True
    user.updated_at = utcnow()
    session.flush()
    logger.info("Email verified for user_id=%s", user.id)
    return user


def request_password_reset(session: Session, email: str, *, request_ip: str = "") -> bool:
    """Issue and send a reset link. Unknown accounts are silently ignored."""
    try:
        email = validate_email(email)
    except ValidationError:
        return False
    user = get_user_by_email(session, email)
    if user is None or not user.is_active:
        return False
    if not allow_password_reset_request(session, email, request_ip):
        return False
    raw = issue_token(session, user, RESET_PASSWORD, request_ip=request_ip)
    send_password_reset_email(recipient=user.email, username=user.username, token=raw)
    record_password_reset_request(session, email, request_ip)
    logger.info("Password reset email issued for user_id=%s", user.id)
    return True


def reset_password_with_token(
    session: Session,
    raw_token: str,
    new_password: str,
    confirmation: str,
) -> User:
    # Validate before consuming so a rejected weak password does not burn the
    # single-use recovery link.
    validate_password(new_password, confirmation)
    user = consume_token(session, raw_token, RESET_PASSWORD)
    user.password_hash = hash_password(new_password)
    user.email_verified = True
    user.session_version = (user.session_version or 1) + 1
    user.updated_at = utcnow()
    # Any other outstanding links for this account become invalid immediately.
    now = utcnow()
    for token in session.scalars(select(AuthToken).where(
        AuthToken.user_id == user.id,
        AuthToken.used_at.is_(None),
    )).all():
        token.used_at = now
    session.flush()
    logger.info("Password reset completed for user_id=%s", user.id)
    return user


# ---------------------------------------------------------------------------
# Account deletion (privacy-preserving anonymisation)
# ---------------------------------------------------------------------------

def delete_account(session: Session, user: User, password: str, confirmation: str) -> None:
    """Erase personal data while retaining attributable research provenance.

    The account row is anonymised and deactivated rather than physically
    removed so public scholarly records keep a stable attribution and the
    last administrator cannot disappear. The privacy policy documents this
    retention explicitly.
    """
    db_user = session.get(User, user.id)
    if db_user is None:
        raise ValidationError("The account could not be found.")
    if not verify_password(password, db_user.password_hash):
        raise ValidationError("The current password is incorrect.")
    if (confirmation or "").strip() != "DELETE":
        raise ValidationError("Type DELETE exactly to confirm account deletion.")
    if db_user.role == "administrator" and db_user.is_active:
        other_admins = session.scalar(select(func.count()).select_from(User).where(
            User.role == "administrator",
            User.is_active.is_(True),
            User.id != db_user.id,
        )) or 0
        if int(other_admins) == 0:
            raise ValidationError("The last active administrator cannot delete their account. "
                                  "Appoint another administrator first.")

    profile = session.get(UserProfile, db_user.id)
    if profile and profile.avatar_path:
        from core.storage import delete_stored_file
        delete_stored_file(profile.avatar_path)

    session.execute(delete(OrganizationMember).where(OrganizationMember.user_id == db_user.id))
    session.execute(delete(Bookmark).where(Bookmark.user_id == db_user.id))
    session.execute(delete(Notification).where(Notification.user_id == db_user.id))
    session.execute(delete(AuthToken).where(AuthToken.user_id == db_user.id))

    suffix = secrets.token_hex(4)
    db_user.username = f"deleted_{db_user.id}_{suffix}"[:32]
    db_user.email = f"deleted+{db_user.id}-{suffix}@invalid.omnology.local"[:255]
    db_user.password_hash = hash_password(f"Aa1!{secrets.token_urlsafe(32)}")
    db_user.is_active = False
    db_user.email_verified = False
    db_user.session_version = (db_user.session_version or 1) + 1
    db_user.updated_at = utcnow()
    if profile:
        profile.full_name = "Deleted contributor"
        profile.bio = ""
        profile.research_interests = ""
        profile.website = ""
        profile.location = ""
        profile.orcid = None
        profile.avatar_path = None
        profile.updated_at = utcnow()
    session.flush()
    logger.info("Account deleted and anonymised: user_id=%s", db_user.id)


# ---------------------------------------------------------------------------
# Streamlit session management
# ---------------------------------------------------------------------------

def start_session(user: User) -> None:
    import streamlit as st

    st.session_state["auth_user_id"] = user.id
    st.session_state["auth_username"] = user.username
    st.session_state["auth_role"] = user.role
    st.session_state["auth_session_version"] = user.session_version or 1
    st.session_state["auth_issued_at"] = utcnow().isoformat()
    st.session_state["auth_last_seen"] = utcnow().isoformat()


def end_session() -> None:
    import streamlit as st

    for key in list(st.session_state.keys()):
        if key.startswith("auth_"):
            st.session_state.pop(key, None)
    st.session_state.pop("current_user", None)


def get_current_user() -> User | None:
    """Return a fresh user row, enforcing idle timeout and session revocation."""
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
        if int(st.session_state.get("auth_session_version") or 0) != int(user.session_version or 1):
            end_session()
            st.warning("Your password changed. Please sign in again.")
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
