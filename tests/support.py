"""Shared constants and factories for the OMNILOGY test suite."""
from __future__ import annotations

from core.authentication import register_user
from database.models import User

PASSWORD = "Str0ng!Password#2026"

def make_user(
    session,
    username: str = "researcher_one",
    role: str = "researcher",
    full_name: str = "Researcher One",
) -> User:
    user = register_user(
        session,
        username=username,
        email=f"{username}@example.org",
        password=PASSWORD,
        confirmation=PASSWORD,
        full_name=full_name,
    )
    if role != "researcher":
        user.role = role
        session.flush()
    return user


def make_repository(
    session,
    owner: User,
    *,
    title: str = "Test Research Repository",
    description: str = "A test repository containing documented evidence and methods.",
    domain: str = "Archaeology",
    visibility: str = "Private",
    published: bool = False,
    tags: list[str] | None = None,
    is_demo: bool = False,
):
    from services.repository_service import create_repository, set_publication_status

    repo = create_repository(
        session,
        owner,
        title=title,
        description=description,
        domain=domain,
        visibility=visibility,
        tags=tags or ["test", "evidence"],
        is_demo=is_demo,
    )
    if published:
        set_publication_status(session, repo, owner, "Published")
    return repo
