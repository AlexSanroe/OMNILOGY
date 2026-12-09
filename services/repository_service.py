"""Research repository lifecycle, collaboration and forks."""
from __future__ import annotations

from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from config.constants import DOMAINS, REPOSITORY_VISIBILITIES
from core.permissions import (
    can_delete_repository,
    can_edit_repository,
    can_manage_collaborators,
    can_view_repository,
    is_administrator,
    require,
)
from core.utilities import new_uuid, owner_label_for_repository, unique_slug, utcnow
from core.validation import ValidationError, clean_text, validate_coordinates, validate_description, validate_title
from database.models import (
    DocumentExtraction,
    Fork,
    OrganizationMember,
    Repository,
    RepositoryCollaborator,
    ResearchContribution,
    ResearchDocument,
    User,
)
from services.notification_service import notify
from services.revision_service import record_revision, repository_metadata
from services.tag_service import set_repository_tags


def _validate_domain(domain: str) -> str:
    clean = clean_text(domain, max_length=80, allow_newlines=False)
    if clean not in DOMAINS:
        raise ValidationError("Choose a valid research domain.")
    return clean


def _validate_visibility(visibility: str) -> str:
    if visibility not in REPOSITORY_VISIBILITIES:
        raise ValidationError("Invalid repository visibility.")
    return visibility


def _organization_allowed(session: Session, user: User, organization_id: int | None) -> None:
    if not organization_id:
        return
    if is_administrator(user):
        return
    member = session.scalar(select(OrganizationMember.id).where(
        OrganizationMember.organization_id == organization_id,
        OrganizationMember.user_id == user.id,
    ))
    if not member:
        raise PermissionError("You can only associate repositories with organizations you belong to.")


def create_repository(
    session: Session,
    owner: User,
    *,
    title: str,
    description: str,
    domain: str,
    subcategory: str = "",
    visibility: str = "Private",
    tags: list[str] | None = None,
    license: str = "CC BY 4.0",
    language: str = "English",
    location_name: str = "",
    latitude: float | None = None,
    longitude: float | None = None,
    organization_id: int | None = None,
    is_demo: bool = False,
    publication_status: str = "Draft",
) -> Repository:
    title = validate_title(title, "Repository title")
    description = validate_description(description)
    domain = _validate_domain(domain)
    visibility = _validate_visibility(visibility)
    if publication_status not in {"Draft", "Published", "Archived"}:
        raise ValidationError("Invalid publication status.")
    validate_coordinates(latitude, longitude)
    _organization_allowed(session, owner, organization_id)
    existing = set(session.scalars(select(Repository.slug)).all())
    repo = Repository(
        uuid=new_uuid(),
        slug=unique_slug(title, existing),
        owner_id=owner.id,
        organization_id=organization_id or None,
        title=title,
        description=description,
        domain=domain,
        subcategory=clean_text(subcategory, max_length=100, allow_newlines=False),
        visibility=visibility,
        publication_status=publication_status,
        license=clean_text(license, max_length=80, allow_newlines=False) or "CC BY 4.0",
        language=clean_text(language, max_length=40, allow_newlines=False) or "English",
        location_name=clean_text(location_name, max_length=255, allow_newlines=False),
        latitude=float(latitude) if latitude is not None else None,
        longitude=float(longitude) if longitude is not None else None,
        is_demo=is_demo,
        published_at=utcnow() if publication_status == "Published" else None,
    )
    session.add(repo)
    session.flush()
    set_repository_tags(session, repo.id, tags or [])
    session.refresh(repo)
    if publication_status == "Published" and visibility == "Private":
        repo.publication_status = "Draft"
        repo.published_at = None
    record_revision(
        session, repo, owner,
        change_description="Repository created" + (" (demonstration data)" if is_demo else ""),
        previous_metadata=None,
        new_metadata=repository_metadata(repo),
    )
    session.flush()
    return repo


def get_repository(
    session: Session,
    *,
    repository_id: int | None = None,
    slug: str | None = None,
    include_deleted: bool = False,
) -> Repository | None:
    stmt = select(Repository).options(
        selectinload(Repository.tags),
        selectinload(Repository.owner).selectinload(User.profile),
        selectinload(Repository.organization),
        selectinload(Repository.fork_of),
        selectinload(Repository.collaborators).selectinload(RepositoryCollaborator.user).selectinload(User.profile),
        selectinload(Repository.locations),
    )
    if repository_id is not None:
        stmt = stmt.where(Repository.id == repository_id)
    elif slug:
        stmt = stmt.where(Repository.slug == slug)
    else:
        return None
    if not include_deleted:
        stmt = stmt.where(Repository.is_deleted.is_(False))
    return session.scalar(stmt)


def list_repositories(
    session: Session,
    *,
    user: User | None = None,
    public_only: bool = False,
    domain: str | None = None,
    tag: str | None = None,
    search: str | None = None,
    owner_id: int | None = None,
    include_drafts: bool = False,
    include_demo: bool = True,
    include_archived: bool = False,
    page: int = 1,
    per_page: int = 12,
) -> tuple[list[Repository], int]:
    stmt = select(Repository).where(Repository.is_deleted.is_(False))
    # This collection function is a public discovery API. Private/draft research
    # is intentionally never returned here; owners use user_repositories().
    stmt = stmt.where(Repository.visibility == "Public", Repository.publication_status == "Published")
    if domain:
        stmt = stmt.where(Repository.domain == domain)
    if owner_id:
        stmt = stmt.where(Repository.owner_id == owner_id)
    if search:
        pattern = f"%{search.strip()[:100]}%"
        stmt = stmt.where(or_(Repository.title.ilike(pattern), Repository.description.ilike(pattern)))
    if tag:
        from database.models import RepositoryTag, Tag
        stmt = stmt.join(RepositoryTag, RepositoryTag.repository_id == Repository.id).join(
            Tag, Tag.id == RepositoryTag.tag_id).where(func.lower(Tag.name) == tag.lower())
    if not include_demo:
        stmt = stmt.where(Repository.is_demo.is_(False))
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = int(session.scalar(count_stmt) or 0)
    stmt = stmt.options(
        selectinload(Repository.tags),
        selectinload(Repository.owner).selectinload(User.profile),
        selectinload(Repository.organization),
    ).order_by(Repository.updated_at.desc()).offset(max(page - 1, 0) * per_page).limit(per_page)
    return list(session.scalars(stmt).all()), total


def user_repositories(session: Session, user: User, include_demo: bool = True) -> list[Repository]:
    stmt = select(Repository).where(
        Repository.is_deleted.is_(False),
        or_(
            Repository.owner_id == user.id,
            Repository.id.in_(select(RepositoryCollaborator.repository_id).where(
                RepositoryCollaborator.user_id == user.id)),
        ),
    ).options(
        selectinload(Repository.tags),
        selectinload(Repository.organization),
        selectinload(Repository.owner).selectinload(User.profile),
    ).order_by(Repository.updated_at.desc())
    if not include_demo:
        stmt = stmt.where(Repository.is_demo.is_(False))
    return list(session.scalars(stmt).all())


def update_repository(
    session: Session,
    repository: Repository,
    actor: User,
    *,
    changes: dict[str, Any],
    change_description: str = "Repository metadata updated",
) -> Repository:
    require(can_edit_repository(session, actor, repository), "Only repository editors may update this repository.")
    before = repository_metadata(repository)
    errors: list[str] = []
    if "title" in changes:
        try:
            repository.title = validate_title(changes["title"], "Repository title")
        except ValidationError as exc:
            errors.append(str(exc))
    if "description" in changes:
        try:
            repository.description = validate_description(changes["description"])
        except ValidationError as exc:
            errors.append(str(exc))
    if "domain" in changes:
        try:
            repository.domain = _validate_domain(changes["domain"])
        except ValidationError as exc:
            errors.append(str(exc))
    if errors:
        raise ValidationError(" ".join(errors))
    for field in ("subcategory", "license", "language", "location_name"):
        if field in changes:
            setattr(repository, field, clean_text(str(changes[field]), max_length=255, allow_newlines=False))
    if "organization_id" in changes:
        org_id = changes["organization_id"] or None
        _organization_allowed(session, actor, org_id)
        repository.organization_id = org_id
    if "latitude" in changes or "longitude" in changes:
        lat = changes.get("latitude", repository.latitude)
        lon = changes.get("longitude", repository.longitude)
        validate_coordinates(lat, lon)
        repository.latitude = float(lat) if lat is not None and lat != "" else None
        repository.longitude = float(lon) if lon is not None and lon != "" else None
    if "tags" in changes:
        set_repository_tags(session, repository.id, changes["tags"] or [])
        session.expire(repository, ["tags"])
    session.flush()
    session.refresh(repository)
    after = repository_metadata(repository)
    record_revision(
        session, repository, actor,
        change_description=clean_text(change_description, max_length=500, allow_newlines=False)
        or "Repository metadata updated",
        previous_metadata=before, new_metadata=after,
    )
    return repository


def set_publication_status(session: Session, repository: Repository, actor: User, status: str) -> Repository:
    require(can_edit_repository(session, actor, repository), "Only repository editors may change publication status.")
    if status not in {"Draft", "Published", "Archived"}:
        raise ValidationError("Invalid publication status.")
    before = repository_metadata(repository)
    if status == "Published" and repository.visibility != "Public":
        raise ValidationError("Set the repository to Public before publishing it to discovery.")
    repository.publication_status = status
    if status == "Published":
        repository.published_at = repository.published_at or utcnow()
        repository.archived_at = None
    elif status == "Archived":
        repository.archived_at = utcnow()
    session.flush()
    after = repository_metadata(repository)
    verb = {"Published": "published to discovery", "Draft": "unpublished", "Archived": "archived"}[status]
    record_revision(session, repository, actor, change_description=f"Repository {verb}",
                    previous_metadata=before, new_metadata=after)
    return repository


def set_visibility(session: Session, repository: Repository, actor: User, visibility: str) -> Repository:
    require(can_edit_repository(session, actor, repository), "Only repository editors may change visibility.")
    visibility = _validate_visibility(visibility)
    before = repository_metadata(repository)
    repository.visibility = visibility
    if visibility == "Private" and repository.publication_status == "Published":
        repository.publication_status = "Draft"
    session.flush()
    after = repository_metadata(repository)
    record_revision(session, repository, actor,
                    change_description=f"Visibility changed to {visibility}",
                    previous_metadata=before, new_metadata=after)
    return repository


def delete_repository(session: Session, repository: Repository, actor: User, confirmation: str) -> None:
    require(can_delete_repository(actor, repository), "Only the owner or an administrator may delete this repository.")
    if (confirmation or "").strip() != repository.title:
        raise ValidationError("Type the exact repository title to confirm deletion.")
    before = repository_metadata(repository)
    repository.is_deleted = True
    repository.deleted_at = utcnow()
    repository.publication_status = "Archived"
    record_revision(session, repository, actor, change_description="Repository moved to deleted state",
                    previous_metadata=before, new_metadata=repository_metadata(repository))
    session.flush()


def add_collaborator(session: Session, repository: Repository, actor: User, user: User, role: str = "Contributor") -> None:
    require(can_manage_collaborators(session, actor, repository),
            "Only the repository owner can manage collaborators.")
    if user.id == repository.owner_id:
        raise ValidationError("The owner already has full access.")
    existing = session.scalar(select(RepositoryCollaborator).where(
        RepositoryCollaborator.repository_id == repository.id,
        RepositoryCollaborator.user_id == user.id,
    ))
    if existing:
        raise ValidationError("This researcher is already a collaborator.")
    session.add(RepositoryCollaborator(
        repository_id=repository.id, user_id=user.id, role=clean_text(role, max_length=40, allow_newlines=False) or "Contributor"
    ))
    notify(session, user.id, title="Added as a repository collaborator",
           message=f"{actor.username} added you to “{repository.title}”.",
           link=f"repo:{repository.id}", kind="collaboration")
    session.flush()


def remove_collaborator(session: Session, repository: Repository, actor: User, collaborator_id: int) -> None:
    require(can_manage_collaborators(session, actor, repository),
            "Only the repository owner can manage collaborators.")
    link = session.scalar(select(RepositoryCollaborator).where(
        RepositoryCollaborator.repository_id == repository.id,
        RepositoryCollaborator.user_id == collaborator_id,
    ))
    if link:
        session.delete(link)
        notify(session, collaborator_id, title="Repository collaboration ended",
               message=f"You were removed from “{repository.title}” by {actor.username}.",
               link=f"repo:{repository.id}", kind="collaboration")
        session.flush()


def find_user(session: Session, identity: str) -> User | None:
    identity = (identity or "").strip()
    if not identity:
        return None
    return session.scalar(select(User).where(or_(User.username == identity, func.lower(User.email) == identity.lower())))


def fork_repository(session: Session, original: Repository, actor: User, *, new_title: str | None = None) -> Repository:
    require(original.visibility == "Public" and original.publication_status == "Published",
            "Only published public research can be forked.")
    require(can_view_repository(session, actor, original), "You do not have access to this research.")
    if original.is_deleted:
        raise ValidationError("This repository is no longer available.")
    title = validate_title(new_title or f"Fork of {original.title}", "Fork title")
    existing = set(session.scalars(select(Repository.slug)).all())
    fork = Repository(
        uuid=new_uuid(),
        slug=unique_slug(title, existing),
        owner_id=actor.id,
        organization_id=None,
        title=title,
        description=original.description,
        domain=original.domain,
        subcategory=original.subcategory,
        visibility="Private",
        publication_status="Draft",
        license=original.license,
        language=original.language,
        location_name=original.location_name,
        latitude=original.latitude,
        longitude=original.longitude,
        fork_of_id=original.id,
        is_demo=original.is_demo,
    )
    session.add(fork)
    session.flush()
    set_repository_tags(session, fork.id, [tag.name for tag in original.tags])
    session.add(Fork(
        original_repository_id=original.id,
        forked_repository_id=fork.id,
        forked_by=actor.id,
        attribution=f"Derived from “{original.title}” by {owner_label_for_repository(original)}. "
                    "The original record is preserved independently.",
    ))
    # Copy contributions and managed files so the fork is self-contained.
    from core.storage import copy_file_to_repository
    for contribution in original.contributions:
        copied = ResearchContribution(
            repository_id=fork.id,
            contributor_id=actor.id,
            title=contribution.title,
            contribution_type=contribution.contribution_type,
            category=contribution.category,
            description=contribution.description,
            research_date=contribution.research_date,
            sources=contribution.sources,
            provenance=(contribution.provenance + "\n\n" if contribution.provenance else "") +
                       f"Forked from repository #{original.id}; original contributor: "
                       f"{contribution.contributor.username if contribution.contributor else 'unknown'}.",
            rights_license=contribution.rights_license,
            visibility="Private",
            review_status="Unverified",
            is_demo=contribution.is_demo,
        )
        session.add(copied)
        session.flush()
    for doc in original.documents:
        if not doc.is_current:
            continue
        try:
            rel, stored, size, digest = copy_file_to_repository(doc.relative_path, fork.uuid)
        except FileNotFoundError:
            continue
        new_doc = ResearchDocument(
            repository_id=fork.id,
            uploaded_by=actor.id,
            original_filename=doc.original_filename,
            stored_filename=stored,
            relative_path=rel,
            extension=doc.extension,
            mime_type=doc.mime_type,
            size_bytes=size,
            sha256=digest,
            description=doc.description,
            is_current=True,
            version_number=doc.version_number,
        )
        session.add(new_doc)
        session.flush()
        if doc.extraction:
            session.add(DocumentExtraction(
                document_id=new_doc.id,
                text=doc.extraction.text,
                char_count=doc.extraction.char_count,
                page_count=doc.extraction.page_count,
                method=f"fork-copy/{doc.extraction.method}"[:40],
                status=doc.extraction.status,
            ))
    session.flush()
    record_revision(
        session, fork, actor,
        change_description=f"Forked from “{original.title}” (repository #{original.id})",
        previous_metadata=None,
        new_metadata=repository_metadata(fork),
    )
    notify(session, original.owner_id, title="Your research was forked",
           message=f"{actor.username} created a derivative of “{original.title}”. "
                   "The original repository is unchanged.",
           link=f"repo:{original.id}", kind="fork")
    session.flush()
    return fork


def bookmark_status(session: Session, user: User | None, repository_id: int) -> bool:
    if not user:
        return False
    from database.models import Bookmark
    return bool(session.scalar(select(Bookmark.id).where(
        Bookmark.user_id == user.id, Bookmark.repository_id == repository_id)))


def toggle_bookmark(session: Session, user: User, repository_id: int) -> bool:
    from database.models import Bookmark
    existing = session.scalar(select(Bookmark).where(
        Bookmark.user_id == user.id, Bookmark.repository_id == repository_id))
    if existing:
        session.delete(existing)
        session.flush()
        return False
    session.add(Bookmark(user_id=user.id, repository_id=repository_id))
    session.flush()
    return True


def add_research_location(
    session: Session,
    repository: Repository,
    actor: User,
    *,
    name: str,
    place_type: str,
    latitude: float | None,
    longitude: float | None,
    description: str = "",
):
    from config.constants import LOCATION_TYPES
    from database.models import ResearchLocation
    require(can_edit_repository(session, actor, repository), "Only repository editors can add locations.")
    if place_type not in LOCATION_TYPES:
        raise ValidationError("Invalid location type.")
    cleaned = clean_text(name, max_length=255, allow_newlines=False)
    if len(cleaned) < 2:
        raise ValidationError("Enter a location name.")
    validate_coordinates(latitude, longitude)
    location = ResearchLocation(
        repository_id=repository.id, name=cleaned, place_type=place_type,
        latitude=float(latitude) if latitude is not None else None,
        longitude=float(longitude) if longitude is not None else None,
        description=clean_text(description, max_length=500, allow_newlines=False),
    )
    session.add(location)
    session.flush()
    return location


def delete_research_location(session: Session, repository: Repository, actor: User, location_id: int) -> None:
    from database.models import ResearchLocation
    require(can_edit_repository(session, actor, repository), "Only repository editors can remove locations.")
    location = session.get(ResearchLocation, location_id)
    if location and location.repository_id == repository.id:
        session.delete(location)
        session.flush()

