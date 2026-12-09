"""Universal digital contribution records."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from config.constants import CONTRIBUTION_TYPES, MAX_DESCRIPTION, REVIEW_STATUSES
from core.permissions import can_edit_repository, can_view_repository, require
from core.utilities import utcnow
from core.validation import ValidationError, clean_text as safe_clean, validate_title
from database.models import Repository, ResearchContribution, ResearchDocument, User
from services.revision_service import record_revision, repository_metadata
from services.tag_service import set_contribution_tags


def create_contribution(
    session: Session,
    repository: Repository,
    contributor: User,
    *,
    title: str,
    contribution_type: str,
    category: str,
    description: str,
    research_date: str = "",
    sources: str = "",
    provenance: str = "",
    rights_license: str = "CC BY 4.0",
    visibility: str = "Public",
    tags: list[str] | None = None,
    is_demo: bool = False,
) -> ResearchContribution:
    require(can_edit_repository(session, contributor, repository),
            "Only repository editors can add contribution records.")
    title = validate_title(title, "Contribution title")
    if contribution_type not in CONTRIBUTION_TYPES:
        raise ValidationError("Choose a valid contribution type.")
    if visibility not in {"Public", "Private"}:
        raise ValidationError("Invalid contribution visibility.")
    if len(description) > MAX_DESCRIPTION:
        raise ValidationError("Contribution description is too long.")
    before = repository_metadata(repository)
    contribution = ResearchContribution(
        repository_id=repository.id,
        contributor_id=contributor.id,
        title=title,
        contribution_type=contribution_type,
        category=safe_clean(category, max_length=80, allow_newlines=False) or repository.domain,
        description=safe_clean(description, max_length=MAX_DESCRIPTION),
        research_date=safe_clean(research_date, max_length=80, allow_newlines=False),
        sources=safe_clean(sources, max_length=MAX_DESCRIPTION),
        provenance=safe_clean(provenance, max_length=MAX_DESCRIPTION),
        rights_license=safe_clean(rights_license, max_length=80, allow_newlines=False) or "CC BY 4.0",
        visibility=visibility,
        review_status="Unverified",
        is_demo=is_demo,
    )
    session.add(contribution)
    session.flush()
    set_contribution_tags(session, contribution.id, tags or [])
    record_revision(
        session, repository, contributor,
        change_description=f"Contribution added: {title}" + (" (demonstration data)" if is_demo else ""),
        previous_metadata=before,
        new_metadata=repository_metadata(repository),
        entity_type="contribution",
        entity_id=contribution.id,
    )
    session.flush()
    return contribution


def get_contribution(session: Session, contribution_id: int) -> ResearchContribution | None:
    return session.scalar(select(ResearchContribution).options(
        selectinload(ResearchContribution.repository),
        selectinload(ResearchContribution.contributor),
        selectinload(ResearchContribution.tags),
        selectinload(ResearchContribution.tag_links),
    ).where(ResearchContribution.id == contribution_id))


def can_view_contribution(session: Session, user: User | None, contribution: ResearchContribution) -> bool:
    if contribution.visibility == "Private" and not can_edit_repository(session, user, contribution.repository):
        return False
    return can_view_repository(session, user, contribution.repository)


def list_contributions(
    session: Session,
    repository: Repository,
    *,
    include_private: bool = False,
    domain: str | None = None,
    search: str = "",
    limit: int = 100,
) -> list[ResearchContribution]:
    stmt = select(ResearchContribution).where(ResearchContribution.repository_id == repository.id)
    if not include_private:
        stmt = stmt.where(ResearchContribution.visibility == "Public")
    if domain:
        stmt = stmt.where(ResearchContribution.category == domain)
    if search:
        pattern = f"%{search.strip()[:100]}%"
        stmt = stmt.where(func.lower(ResearchContribution.title).like(pattern.lower()))
    stmt = stmt.options(
        selectinload(ResearchContribution.tags),
        selectinload(ResearchContribution.contributor),
    ).order_by(ResearchContribution.created_at.desc()).limit(limit)
    return list(session.scalars(stmt).all())


def update_contribution(
    session: Session,
    contribution: ResearchContribution,
    actor: User,
    *,
    changes: dict,
) -> ResearchContribution:
    repository = contribution.repository
    require(can_edit_repository(session, actor, repository),
            "Only repository editors can update contribution records.")
    before = repository_metadata(repository)
    if "title" in changes:
        contribution.title = validate_title(changes["title"], "Contribution title")
    if "description" in changes:
        contribution.description = safe_clean(changes["description"], max_length=MAX_DESCRIPTION)
    if "sources" in changes:
        contribution.sources = safe_clean(changes["sources"], max_length=MAX_DESCRIPTION)
    if "provenance" in changes:
        contribution.provenance = safe_clean(changes["provenance"], max_length=MAX_DESCRIPTION)
    if "review_status" in changes:
        if changes["review_status"] not in REVIEW_STATUSES:
            raise ValidationError("Invalid review status.")
        contribution.review_status = changes["review_status"]
    if "visibility" in changes and changes["visibility"] in {"Public", "Private"}:
        contribution.visibility = changes["visibility"]
    if "tags" in changes:
        set_contribution_tags(session, contribution.id, changes["tags"] or [])
        session.expire(contribution, ["tags"])
    contribution.updated_at = utcnow()
    session.flush()
    record_revision(
        session, repository, actor,
        change_description=f"Contribution updated: {contribution.title}",
        previous_metadata=before,
        new_metadata=repository_metadata(repository),
        entity_type="contribution",
        entity_id=contribution.id,
    )
    return contribution


def delete_contribution(session: Session, contribution: ResearchContribution, actor: User) -> None:
    repository = contribution.repository
    require(can_edit_repository(session, actor, repository),
            "Only repository editors can delete contribution records.")
    if session.scalar(select(ResearchDocument.id).where(ResearchDocument.contribution_id == contribution.id)):
        raise ValidationError("Remove or detach linked documents before deleting this contribution.")
    before = repository_metadata(repository)
    title = contribution.title
    session.delete(contribution)
    session.flush()
    record_revision(
        session, repository, actor,
        change_description=f"Contribution removed: {title}",
        previous_metadata=before, new_metadata=repository_metadata(repository),
    )
