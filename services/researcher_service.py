"""Public researcher profiles, avatar storage and profile editing."""
from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from core.authentication import change_password
from core.permissions import is_authenticated, require
from core.storage import local_copy, read_file_bytes, save_file
from core.utilities import utcnow
from core.validation import ValidationError, clean_text, safe_filename, validate_http_url
from database.models import (
    Organization,
    OrganizationMember,
    Repository,
    ResearchContribution,
    User,
    UserProfile,
)
from services.organization_service import set_profile_affiliation


def get_profile_user(session: Session, username: str) -> User | None:
    return session.scalar(select(User).options(
        selectinload(User.profile).selectinload(UserProfile.organization),
        selectinload(User.memberships).selectinload(OrganizationMember.organization),
        selectinload(User.owned_repositories),
    ).where(func.lower(User.username) == username.strip().lower(), User.is_active.is_(True)))


def public_profile_stats(session: Session, user: User) -> dict:
    repo_count = int(session.scalar(select(func.count()).select_from(Repository).where(
        Repository.owner_id == user.id,
        Repository.visibility == "Public",
        Repository.publication_status == "Published",
        Repository.is_deleted.is_(False),
    )) or 0)
    contributions = int(session.scalar(select(func.count()).select_from(ResearchContribution).join(
        Repository, Repository.id == ResearchContribution.repository_id).where(
        ResearchContribution.contributor_id == user.id,
        ResearchContribution.visibility == "Public",
        Repository.visibility == "Public",
        Repository.publication_status == "Published",
        Repository.is_deleted.is_(False),
    )) or 0)
    # Public researcher pages never count demo records as genuine output.
    demo_count = int(session.scalar(select(func.count()).select_from(Repository).where(
        Repository.owner_id == user.id, Repository.is_demo.is_(True))) or 0)
    return {"public_repositories": repo_count, "public_contributions": contributions,
            "demo_owned_repositories": demo_count}


def list_researchers(session: Session, *, search: str = "", limit: int = 100) -> list[User]:
    stmt = select(User).options(
        selectinload(User.profile).selectinload(UserProfile.organization),
        selectinload(User.owned_repositories),
    ).where(User.is_active.is_(True)).order_by(User.username)
    if search:
        pattern = f"%{search.strip()[:100]}%"
        stmt = stmt.outerjoin(UserProfile, UserProfile.user_id == User.id).where(or_(
            User.username.ilike(pattern), UserProfile.full_name.ilike(pattern),
            UserProfile.research_interests.ilike(pattern),
        ))
    return list(session.scalars(stmt.limit(limit)).all())


def update_profile(
    session: Session,
    user: User,
    *,
    full_name: str,
    bio: str,
    research_interests: str,
    website: str,
    location: str,
    orcid: str,
    organization_id: int | None,
) -> None:
    require(is_authenticated(user), "Sign in to update your profile.")
    profile = session.get(UserProfile, user.id)
    if profile is None:
        profile = UserProfile(user_id=user.id)
        session.add(profile)
        session.flush()
    profile.full_name = clean_text(full_name, max_length=160, allow_newlines=False)
    if not profile.full_name:
        raise ValidationError("Display name is required.")
    profile.bio = clean_text(bio, max_length=3000)
    profile.research_interests = clean_text(research_interests, max_length=1000)
    profile.website = validate_http_url(website)
    profile.location = clean_text(location, max_length=180, allow_newlines=False)
    if orcid:
        cleaned = clean_text(orcid, max_length=40, allow_newlines=False)
        if not cleaned.replace("-", "").replace("X", "").isdigit() or len(cleaned.replace("-", "")) != 16:
            raise ValidationError("ORCID should contain 16 digits, usually formatted 0000-0000-0000-0000.")
        profile.orcid = cleaned
    else:
        profile.orcid = None
    if organization_id:
        org = session.get(Organization, organization_id)
        if not org:
            raise ValidationError("The selected organization was not found.")
    set_profile_affiliation(session, user, organization_id)
    session.flush()


def upload_avatar(session: Session, user: User, file_obj: object, filename: str, mime_type: str = "") -> str:
    require(is_authenticated(user), "Sign in to update your profile picture.")
    safe = safe_filename(filename)
    extension = safe.rsplit(".", 1)[-1].lower() if "." in safe else ""
    if extension not in {"png", "jpg", "jpeg", "webp"}:
        raise ValidationError("Profile photographs must be PNG, JPEG or WebP.")
    stored = save_file(file_obj, filename=safe, mime_type=mime_type,
                       repository_uuid="profile-avatars", max_bytes=5 * 1024 * 1024)
    # Verify the image decodes as a real image; keep the uploaded file unchanged.
    try:
        from PIL import Image
        with local_copy(stored.relative_path) as path, Image.open(path) as image:
            image.verify()
    except Exception as exc:
        from core.storage import delete_stored_file
        delete_stored_file(stored.relative_path)
        raise ValidationError("The uploaded profile picture is not a readable image.") from exc
    profile = session.get(UserProfile, user.id)
    if profile is None:
        profile = UserProfile(user_id=user.id)
        session.add(profile)
    profile.avatar_path = stored.relative_path
    profile.updated_at = utcnow()
    session.flush()
    return stored.relative_path


def avatar_bytes(profile: UserProfile | None) -> bytes | None:
    if not profile or not profile.avatar_path:
        return None
    try:
        return read_file_bytes(profile.avatar_path, max_bytes=8 * 1024 * 1024)
    except (FileNotFoundError, ValidationError):
        return None


def update_password(session: Session, user: User, current: str, new: str, confirmation: str) -> None:
    change_password(session, user, current, new, confirmation)


def public_repositories_for_user(session: Session, user_id: int, limit: int = 30) -> list[Repository]:
    return list(session.scalars(select(Repository).where(
        Repository.owner_id == user_id,
        Repository.visibility == "Public",
        Repository.publication_status == "Published",
        Repository.is_deleted.is_(False),
    ).options(
        selectinload(Repository.tags),
        selectinload(Repository.owner).selectinload(User.profile),
        selectinload(Repository.organization),
    ).order_by(Repository.updated_at.desc()).limit(limit)).all())
