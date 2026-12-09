"""Centralized authorization rules.

Views must never rely only on hidden UI: every state-changing service checks
permissions again server-side.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import Repository, RepositoryCollaborator, User


def is_authenticated(user: User | None) -> bool:
    return user is not None and bool(user.is_active)


def is_administrator(user: User | None) -> bool:
    return is_authenticated(user) and user.role == "administrator"


def is_moderator(user: User | None) -> bool:
    return is_authenticated(user) and user.role in {"moderator", "administrator"}


def is_collaborator(session: Session, user: User | None, repository: Repository) -> bool:
    if not is_authenticated(user):
        return False
    if repository.owner_id == user.id:
        return True
    return bool(session.scalar(
        select(RepositoryCollaborator.id).where(
            RepositoryCollaborator.repository_id == repository.id,
            RepositoryCollaborator.user_id == user.id,
        )
    ))


def can_view_repository(session: Session, user: User | None, repository: Repository) -> bool:
    if repository.is_deleted:
        return is_administrator(user)
    if is_administrator(user) or is_collaborator(session, user, repository):
        return True
    if repository.visibility == "Public" and repository.publication_status == "Published":
        return True
    return False


def can_edit_repository(session: Session, user: User | None, repository: Repository) -> bool:
    return can_view_repository(session, user, repository) and (
        is_collaborator(session, user, repository) or is_administrator(user)
    )


def can_manage_collaborators(session: Session, user: User | None, repository: Repository) -> bool:
    if not is_authenticated(user):
        return False
    return repository.owner_id == user.id or is_administrator(user)


def can_delete_repository(user: User | None, repository: Repository) -> bool:
    return is_authenticated(user) and (
        repository.owner_id == user.id or is_administrator(user)
    )


def can_review_proposals(session: Session, user: User | None, repository: Repository) -> bool:
    return can_edit_repository(session, user, repository)


def can_moderate(user: User | None) -> bool:
    return is_moderator(user)


def can_create_research(user: User | None) -> bool:
    return is_authenticated(user)


def can_manage_organization(user: User | None, created_by_id: int | None) -> bool:
    return is_administrator(user) or (
        is_authenticated(user) and user.id == created_by_id
    )


def require(condition: bool, message: str = "You do not have permission to perform this action.") -> None:
    if not condition:
        raise PermissionError(message)
