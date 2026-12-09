"""Tag resolution shared by research services."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database.models import ContributionTag, RepositoryTag, Tag
from core.utilities import slugify


def get_or_create_tag(session: Session, name: str) -> Tag:
    clean = " ".join(name.split())[:60]
    existing = session.scalar(select(Tag).where(func.lower(Tag.name) == clean.lower()))
    if existing:
        return existing
    slug = slugify(clean)
    suffix = 2
    base = slug
    while session.scalar(select(Tag.id).where(Tag.slug == slug)):
        slug = f"{base}-{suffix}"
        suffix += 1
    tag = Tag(name=clean, slug=slug)
    session.add(tag)
    session.flush()
    return tag


def set_repository_tags(session: Session, repository_id: int, tag_names: list[str]) -> None:
    existing = {link.tag_id for link in session.scalars(select(RepositoryTag).where(
        RepositoryTag.repository_id == repository_id)).all()}
    desired: set[int] = set()
    for name in tag_names:
        tag = get_or_create_tag(session, name)
        desired.add(tag.id)
        if tag.id not in existing:
            session.add(RepositoryTag(repository_id=repository_id, tag_id=tag.id))
    for tag_id in existing - desired:
        link = session.get(RepositoryTag, (repository_id, tag_id))
        if link:
            session.delete(link)
    session.flush()


def set_contribution_tags(session: Session, contribution_id: int, tag_names: list[str]) -> None:
    existing = {link.tag_id for link in session.scalars(select(ContributionTag).where(
        ContributionTag.contribution_id == contribution_id)).all()}
    desired: set[int] = set()
    for name in tag_names:
        tag = get_or_create_tag(session, name)
        desired.add(tag.id)
        if tag.id not in existing:
            session.add(ContributionTag(contribution_id=contribution_id, tag_id=tag.id))
    for tag_id in existing - desired:
        link = session.get(ContributionTag, (contribution_id, tag_id))
        if link:
            session.delete(link)
    session.flush()
