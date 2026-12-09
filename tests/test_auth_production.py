"""Production authentication flows: verification, reset, limits and deletion."""
from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from config.settings import settings
from core.auth_tokens import RESET_PASSWORD, VERIFY_EMAIL, issue_token
from core.authentication import (
    authenticate,
    authenticate_with_status,
    confirm_email_verification,
    delete_account,
    request_email_verification,
    request_password_reset,
    reset_password_with_token,
)
from core.rate_limit import (
    allow_registration,
    clear_login_failures,
    login_is_locked,
    record_login_failure,
    record_registration,
)
from core.utilities import utcnow
from core.validation import ValidationError
from database.models import AuthToken, LoginAttempt, Repository, User, UserProfile
from support import PASSWORD, make_repository, make_user


@pytest.fixture
def verified_mode():
    original = settings.require_email_verification
    object.__setattr__(settings, "require_email_verification", True)
    try:
        yield
    finally:
        object.__setattr__(settings, "require_email_verification", original)


def test_verification_is_required_before_login(session, verified_mode, monkeypatch):
    sent: dict[str, str] = {}

    def capture_verification(*, recipient, username, token):
        sent["recipient"] = recipient
        sent["token"] = token

    monkeypatch.setattr("core.authentication.send_verification_email", capture_verification)
    user = make_user(session, "verify_me")
    assert user.email_verified is False
    assert authenticate(session, user.username, PASSWORD) is None
    assert authenticate_with_status(session, user.username, PASSWORD)[1] == "unverified"

    assert request_email_verification(session, user.email) is True
    assert sent["recipient"] == user.email
    assert sent["token"]

    verified = confirm_email_verification(session, sent["token"])
    assert verified.id == user.id
    assert verified.email_verified is True
    assert authenticate(session, user.username, PASSWORD).id == user.id


def test_verification_token_is_single_use_and_expires(session):
    user = make_user(session, "token_user")
    token = issue_token(session, user, VERIFY_EMAIL)
    assert confirm_email_verification(session, token).email_verified is True
    with pytest.raises(ValidationError):
        confirm_email_verification(session, token)

    user.email_verified = False
    session.flush()
    expired = issue_token(session, user, VERIFY_EMAIL)
    record = session.scalar(select(AuthToken).where(AuthToken.purpose == VERIFY_EMAIL,
                                                    AuthToken.used_at.is_(None)))
    record.expires_at = utcnow() - timedelta(minutes=1)
    session.flush()
    with pytest.raises(ValidationError):
        confirm_email_verification(session, expired)


def test_password_reset_changes_password_marks_email_verified_and_revokes_tokens(session, monkeypatch):
    sent: dict[str, str] = {}

    def capture_reset(*, recipient, username, token):
        sent["token"] = token

    monkeypatch.setattr("core.authentication.send_password_reset_email", capture_reset)
    user = make_user(session, "reset_user")
    original_version = user.session_version
    assert request_password_reset(session, user.email) is True
    reset_token = sent["token"]
    reset = reset_password_with_token(session, reset_token, "N3w!Password#2026", "N3w!Password#2026")
    assert reset.id == user.id
    assert reset.email_verified is True
    assert reset.session_version == original_version + 1
    assert authenticate(session, user.username, PASSWORD) is None
    assert authenticate(session, user.username, "N3w!Password#2026").id == user.id
    with pytest.raises(ValidationError):
        reset_password_with_token(session, reset_token, PASSWORD, PASSWORD)


def test_reset_rejects_weak_password_without_consuming_token(session):
    user = make_user(session, "reset_validation")
    token = issue_token(session, user, RESET_PASSWORD)
    with pytest.raises(ValidationError):
        reset_password_with_token(session, token, "short", "short")
    # The rejected attempt must not burn the single-use recovery link.
    reset = reset_password_with_token(session, token, "N3w!Password#2026", "N3w!Password#2026")
    assert reset.id == user.id
    assert authenticate(session, user.username, "N3w!Password#2026").id == user.id


def test_unknown_reset_and_verification_requests_do_not_reveal_accounts(session):
    assert request_password_reset(session, "nobody@example.org") is False
    assert request_email_verification(session, "nobody@example.org") is False
    assert session.scalar(select(func.count()).select_from(LoginAttempt)) == 0


def test_reset_requests_are_rate_limited_per_identity(session, monkeypatch):
    monkeypatch.setattr("core.authentication.send_password_reset_email",
                        lambda **kwargs: None)
    user = make_user(session, "rate_reset")
    outcomes = [request_password_reset(session, user.email) for _ in range(5)]
    assert outcomes[:3] == [True, True, True]
    assert outcomes[3:] == [False, False]


def test_login_lockout_and_successful_clear(session):
    identity = "locked_account"
    assert login_is_locked(session, identity) is False
    for _ in range(settings.login_max_attempts):
        record_login_failure(session, identity, "203.0.113.7")
    assert login_is_locked(session, identity, "203.0.113.7") is True
    clear_login_failures(session, identity, "203.0.113.7")
    assert login_is_locked(session, identity, "203.0.113.7") is False


def test_registration_limit_is_per_network_not_global(session):
    for _ in range(settings.registration_max_per_hour):
        record_registration(session, "198.51.100.1")
    assert allow_registration(session, "198.51.100.1") is False
    assert allow_registration(session, "198.51.100.2") is True
    assert allow_registration(session, "") is True


def test_account_deletion_anonymises_profile_but_preserves_research(session):
    user = make_user(session, "delete_me", full_name="Delete Me")
    repo = make_repository(session, user, title="Preserved Research")
    profile = session.get(UserProfile, user.id)
    profile.bio = "Personal biography"
    session.flush()
    with pytest.raises(ValidationError):
        delete_account(session, user, PASSWORD, "delete")
    with pytest.raises(ValidationError):
        delete_account(session, user, "wrong-password", "DELETE")
    delete_account(session, user, PASSWORD, "DELETE")
    session.flush()

    db_user = session.get(User, user.id)
    assert db_user.is_active is False
    assert db_user.username.startswith(f"deleted_{user.id}_")
    assert db_user.email.startswith("deleted+")
    assert db_user.email_verified is False
    assert db_user.session_version >= 2
    assert session.get(UserProfile, user.id).full_name == "Deleted contributor"
    assert session.get(UserProfile, user.id).bio == ""
    preserved = session.get(Repository, repo.id)
    assert preserved.owner_id == user.id
    assert session.scalar(select(func.count()).select_from(AuthToken).where(
        AuthToken.user_id == user.id)) == 0
    assert authenticate(session, user.username, PASSWORD) is None


def test_last_active_administrator_cannot_delete_account(session):
    admin = make_user(session, "sole_admin", role="administrator")
    with pytest.raises(ValidationError, match="last active administrator"):
        delete_account(session, admin, PASSWORD, "DELETE")
    second = make_user(session, "second_admin", role="administrator")
    delete_account(session, admin, PASSWORD, "DELETE")
    session.flush()
    assert session.get(User, admin.id).is_active is False
    assert session.get(User, second.id).is_active is True
