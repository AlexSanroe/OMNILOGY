"""Authentication, first-run administration and password security tests."""
from __future__ import annotations

import pytest

from core.authentication import (
    authenticate,
    change_password,
    create_first_administrator,
    get_user_by_email,
    get_user_by_username,
    hash_password,
    users_exist,
    verify_password,
)
from core.validation import ValidationError
from support import PASSWORD


def test_first_run_creates_administrator_and_blocks_second_setup(session):
    assert users_exist(session) is False
    admin = create_first_administrator(
        session,
        username="FirstCurator",
        email="Curator@Example.org",
        password=PASSWORD,
        confirmation=PASSWORD,
        full_name="First Curator",
    )
    assert admin.role == "administrator"
    assert admin.username == "FirstCurator"
    assert users_exist(session) is True
    assert get_user_by_email(session, "curator@example.org") is admin
    assert get_user_by_username(session, "firstcurator") is admin
    with pytest.raises(ValidationError):
        create_first_administrator(
            session,
            username="AnotherAdmin",
            email="another@example.org",
            password=PASSWORD,
            confirmation=PASSWORD,
            full_name="Another Admin",
        )


def test_password_hashing_uses_bcrypt_and_verifies():
    digest = hash_password(PASSWORD)
    assert digest != PASSWORD
    assert digest.startswith("$2")
    assert verify_password(PASSWORD, digest) is True
    assert verify_password(PASSWORD + "x", digest) is False


def test_authenticate_accepts_username_or_email_and_rejects_bad_credentials(session, user):
    assert user.last_login_at is None
    assert authenticate(session, user.username, PASSWORD).id == user.id
    assert user.last_login_at is not None
    first_login = user.last_login_at
    assert authenticate(session, user.email.upper(), PASSWORD).id == user.id
    assert user.last_login_at >= first_login
    assert authenticate(session, user.username, "wrong password") is None
    assert authenticate(session, "missing_user", PASSWORD) is None
    user.is_active = False
    session.flush()
    assert authenticate(session, user.username, PASSWORD) is None


def test_registration_rejects_duplicates_and_weak_passwords(session, user):
    from core.authentication import register_user

    with pytest.raises(ValidationError):
        register_user(session, username=user.username, email="new@example.org",
                      password=PASSWORD, confirmation=PASSWORD, full_name="Duplicate")
    with pytest.raises(ValidationError):
        register_user(session, username="another_user", email=user.email,
                      password=PASSWORD, confirmation=PASSWORD, full_name="Duplicate Email")
    with pytest.raises(ValidationError):
        register_user(session, username="weak_user", email="weak@example.org",
                      password="short", confirmation="short", full_name="Weak")
    with pytest.raises(ValidationError):
        register_user(session, username="mismatch_user", email="mismatch@example.org",
                      password=PASSWORD, confirmation=PASSWORD + "x", full_name="Mismatch")


def test_change_password_requires_current_password_and_confirmation(session, user):
    with pytest.raises(ValidationError):
        change_password(session, user, "wrong-current", "N3w!Password#2026", "N3w!Password#2026")
    with pytest.raises(ValidationError):
        change_password(session, user, PASSWORD, "N3w!Password#2026", "different")
    change_password(session, user, PASSWORD, "N3w!Password#2026", "N3w!Password#2026")
    session.flush()
    assert authenticate(session, user.username, "N3w!Password#2026").id == user.id
    assert authenticate(session, user.username, PASSWORD) is None


def test_change_password_persists_when_user_object_is_detached(session, user):
    session.expunge(user)
    change_password(session, user, PASSWORD, "D3tached!Password#2026", "D3tached!Password#2026")
    session.commit()
    assert authenticate(session, user.username, "D3tached!Password#2026").id == user.id
    assert authenticate(session, user.username, PASSWORD) is None
