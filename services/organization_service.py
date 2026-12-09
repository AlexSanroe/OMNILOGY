"""Researcher organizations and verified membership records."""
from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from config.constants import ORGANIZATION_TYPES
from core.permissions import can_moderate, is_authenticated, require
from core.utilities import unique_slug, utcnow
from core.validation import ValidationError, clean_text, validate_email, validate_http_url, validate_title
from database.models import Organization, OrganizationMember, Repository, User, UserProfile


def create_organization(
    session: Session,
    creator: User,
    *,
    name: str,
    org_type: str,
    description: str = "",
    country: str = "",
    website: str = "",
    contact_email: str = "",
) -> Organization:
    require(is_authenticated(creator), "Sign in to create an organization.")
    name = validate_title(name, "Organization name")
    if org_type not in ORGANIZATION_TYPES:
        raise ValidationError("Choose a valid organization type.")
    if session.scalar(select(Organization.id).where(func.lower(Organization.name) == name.lower())):
        raise ValidationError("An organization with this name already exists.")
    email = validate_email(contact_email) if contact_email.strip() else ""
    website = validate_http_url(website)
    slugs = set(session.scalars(select(Organization.slug)).all())
    org = Organization(
        name=name,
        slug=unique_slug(name, slugs),
        org_type=org_type,
        description=clean_text(description, max_length=10000),
        country=clean_text(country, max_length=120, allow_newlines=False),
        website=website,
        contact_email=email,
        verified=False,
        created_by=creator.id,
    )
    session.add(org)
    session.flush()
    session.add(OrganizationMember(
        organization_id=org.id, user_id=creator.id, role="Founder",
    ))
    session.flush()
    return org


def get_organization(session: Session, organization_id: int | None = None, slug: str | None = None) -> Organization | None:
    stmt = select(Organization).options(
        selectinload(Organization.members).selectinload(OrganizationMember.user).selectinload(User.profile),
        selectinload(Organization.repositories),
    )
    if organization_id:
        stmt = stmt.where(Organization.id == organization_id)
    elif slug:
        stmt = stmt.where(Organization.slug == slug)
    else:
        return None
    return session.scalar(stmt)


def list_organizations(
    session: Session,
    *,
    search: str = "",
    org_type: str | None = None,
    limit: int = 100,
) -> list[Organization]:
    stmt = select(Organization).options(
        selectinload(Organization.members),
        selectinload(Organization.repositories),
    )
    if search:
        pattern = f"%{search.strip()[:100]}%"
        stmt = stmt.where(or_(Organization.name.ilike(pattern), Organization.description.ilike(pattern)))
    if org_type:
        stmt = stmt.where(Organization.org_type == org_type)
    return list(session.scalars(stmt.order_by(Organization.verified.desc(), Organization.name).limit(limit)).all())


def join_organization(session: Session, org: Organization, user: User, role: str = "Member") -> OrganizationMember:
    require(is_authenticated(user), "Sign in to join an organization.")
    existing = session.scalar(select(OrganizationMember).where(
        OrganizationMember.organization_id == org.id,
        OrganizationMember.user_id == user.id,
    ))
    if existing:
        raise ValidationError("You are already a member of this organization.")
    membership = OrganizationMember(organization_id=org.id, user_id=user.id, role=role[:60])
    session.add(membership)
    session.flush()
    return membership


def leave_organization(session: Session, org: Organization, user: User) -> None:
    membership = session.scalar(select(OrganizationMember).where(
        OrganizationMember.organization_id == org.id,
        OrganizationMember.user_id == user.id,
    ))
    if membership is None:
        raise ValidationError("You are not a member of this organization.")
    if org.created_by == user.id:
        raise ValidationError("The organization creator cannot leave it. An administrator must transfer or remove the organization.")
    session.delete(membership)
    session.flush()


def update_organization(session: Session, org: Organization, actor: User, changes: dict) -> Organization:
    require(is_authenticated(actor) and (org.created_by == actor.id or can_moderate(actor)),
            "Only the organization creator or a moderator can update it.")
    if "name" in changes:
        new_name = validate_title(changes["name"], "Organization name")
        duplicate = session.scalar(select(Organization.id).where(
            func.lower(Organization.name) == new_name.lower(), Organization.id != org.id))
        if duplicate:
            raise ValidationError("An organization with this name already exists.")
        org.name = new_name
    if "org_type" in changes:
        if changes["org_type"] not in ORGANIZATION_TYPES:
            raise ValidationError("Invalid organization type.")
        org.org_type = changes["org_type"]
    if "description" in changes:
        org.description = clean_text(changes["description"], max_length=10000)
    if "country" in changes:
        org.country = clean_text(changes["country"], max_length=120, allow_newlines=False)
    if "website" in changes:
        org.website = validate_http_url(changes["website"])
    if "contact_email" in changes:
        org.contact_email = validate_email(changes["contact_email"]) if str(changes["contact_email"]).strip() else ""
    if "verified" in changes and can_moderate(actor):
        org.verified = bool(changes["verified"])
    org.updated_at = utcnow()
    session.flush()
    return org


def set_profile_affiliation(session: Session, user: User, organization_id: int | None) -> None:
    profile = session.get(UserProfile, user.id)
    if profile is None:
        profile = UserProfile(user_id=user.id)
        session.add(profile)
    if organization_id and not session.scalar(select(OrganizationMember.id).where(
        OrganizationMember.organization_id == organization_id,
        OrganizationMember.user_id == user.id,
    )):
        raise ValidationError("Join the organization before displaying it as your affiliation.")
    profile.organization_id = organization_id
    session.flush()


def public_repositories_for_organization(session: Session, org: Organization) -> list[Repository]:
    return list(session.scalars(select(Repository).where(
        Repository.organization_id == org.id,
        Repository.visibility == "Public",
        Repository.publication_status == "Published",
        Repository.is_deleted.is_(False),
    ).order_by(Repository.updated_at.desc())).all())
