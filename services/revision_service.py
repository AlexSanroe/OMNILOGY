"""Research version history and metadata restoration.

Revisions are append-only. Restoring an earlier version creates a new revision,
so evidence and provenance are never silently overwritten.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from core.permissions import can_edit_repository, require
from core.utilities import json_dumps, json_loads
from database.models import Repository, ResearchDocument, Revision, RevisionFile, User
from services.tag_service import set_repository_tags

TRACKED_FIELDS = (
    "title", "description", "domain", "subcategory", "visibility", "publication_status",
    "license", "language", "location_name", "latitude", "longitude", "organization_id",
)


def repository_metadata(repository: Repository) -> dict[str, Any]:
    data = {field: getattr(repository, field) for field in TRACKED_FIELDS}
    data["tags"] = sorted(tag.name for tag in repository.tags)
    return data


def _next_version(session: Session, repository_id: int) -> int:
    current = session.scalar(select(func.max(Revision.version_number)).where(
        Revision.repository_id == repository_id)) or 0
    return int(current) + 1


def record_revision(
    session: Session,
    repository: Repository,
    actor: User | None,
    *,
    change_description: str,
    previous_metadata: dict[str, Any] | None,
    new_metadata: dict[str, Any] | None,
    entity_type: str = "repository",
    entity_id: int | None = None,
    file_actions: list[dict[str, Any]] | None = None,
) -> Revision:
    """Add an immutable revision inside the caller's transaction."""
    session.flush()
    version = _next_version(session, repository.id)
    current_docs = list(session.scalars(select(ResearchDocument).where(
        ResearchDocument.repository_id == repository.id,
        ResearchDocument.is_current.is_(True),
    )).all())
    revision = Revision(
        repository_id=repository.id,
        version_number=version,
        created_by=actor.id if actor else None,
        entity_type=entity_type,
        entity_id=entity_id if entity_id is not None else repository.id,
        change_description=(change_description or "Research updated")[:500],
        previous_metadata=json_dumps(previous_metadata or {}),
        new_metadata=json_dumps(new_metadata or {}),
        file_manifest=json_dumps([
            {"document_id": doc.id, "filename": doc.original_filename, "sha256": doc.sha256,
             "action": "snapshot"} for doc in current_docs
        ]),
    )
    session.add(revision)
    session.flush()
    for doc in current_docs:
        session.add(RevisionFile(
            revision_id=revision.id, document_id=doc.id, filename=doc.original_filename,
            sha256=doc.sha256, action="snapshot",
        ))
    for action in file_actions or []:
        session.add(RevisionFile(
            revision_id=revision.id,
            document_id=action.get("document_id"),
            filename=(action.get("filename") or "")[:255],
            sha256=(action.get("sha256") or "")[:64],
            action=(action.get("action") or "changed")[:30],
        ))
    repository.updated_at = revision.created_at
    session.flush()
    return revision


def list_revisions(session: Session, repository_id: int) -> list[Revision]:
    return list(session.scalars(select(Revision).options(
        selectinload(Revision.creator),
        selectinload(Revision.files),
    ).where(
        Revision.repository_id == repository_id).order_by(Revision.version_number.desc())).all())


def get_revision(session: Session, repository: Repository, version_number: int) -> Revision | None:
    return session.scalar(select(Revision).where(
        Revision.repository_id == repository.id,
        Revision.version_number == version_number,
    ))


def restore_metadata(
    session: Session,
    repository: Repository,
    version_number: int,
    actor: User,
) -> Revision:
    require(can_edit_repository(session, actor, repository), "Only repository editors can restore a version.")
    revision = get_revision(session, repository, version_number)
    if revision is None:
        raise ValueError("Revision not found.")
    target = json_loads(revision.new_metadata, {}) or {}
    if not target:
        raise ValueError("This revision does not contain restorable metadata.")
    before = repository_metadata(repository)
    for field in TRACKED_FIELDS:
        if field in target:
            setattr(repository, field, target[field])
    tags = target.get("tags")
    if isinstance(tags, list):
        set_repository_tags(session, repository.id, [str(t) for t in tags])
        session.expire(repository, ["tags"])
    session.flush()
    after = repository_metadata(repository)
    return record_revision(
        session,
        repository,
        actor,
        change_description=f"Restored metadata from version {version_number}",
        previous_metadata=before,
        new_metadata=after,
    )


def diff_metadata(previous: dict[str, Any], new: dict[str, Any]) -> list[dict[str, Any]]:
    changes: list[dict[str, Any]] = []
    for key in sorted(set(previous) | set(new)):
        before = previous.get(key)
        after = new.get(key)
        if before != after:
            changes.append({"field": key, "before": before, "after": after})
    return changes
