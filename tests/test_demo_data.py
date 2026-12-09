"""Demonstration data must be clearly labelled, fictional and cleanly removable."""
from __future__ import annotations

from sqlalchemy import func, select

from database.models import (
    MuseumCollection,
    MuseumObject,
    Organization,
    Repository,
    ResearchContribution,
    User,
)
from services.demo_service import remove_demo_data, seed_demo_data
from support import make_repository, make_user


def test_demo_seed_creates_labelled_fictional_records_and_is_idempotent(session):
    result = seed_demo_data(session)
    assert result["created"] is True
    assert result["repositories"] == 7
    demo_repos = list(session.scalars(select(Repository).where(Repository.is_demo.is_(True))).all())
    assert len(demo_repos) == 7
    assert all(repo.title.startswith("DEMONSTRATION — ") for repo in demo_repos)
    assert all(repo.visibility == "Public" for repo in demo_repos)
    assert all(repo.publication_status == "Published" for repo in demo_repos)
    demo_contributions = list(session.scalars(select(ResearchContribution).where(
        ResearchContribution.is_demo.is_(True))).all())
    assert demo_contributions
    assert all(item.title.startswith("DEMONSTRATION — ") for item in demo_contributions)
    assert session.scalar(select(func.count()).select_from(MuseumObject).where(
        MuseumObject.is_demo.is_(True))) == 2
    assert session.scalar(select(func.count()).select_from(MuseumCollection).where(
        MuseumCollection.is_demo.is_(True))) == 2
    assert session.scalar(select(func.count()).select_from(Organization).where(
        Organization.is_demo.is_(True))) == 2
    assert seed_demo_data(session)["created"] is False


def test_removing_demo_data_preserves_real_records(session):
    real_user = make_user(session, "real_researcher", full_name="Real Researcher")
    real_repo = make_repository(
        session, real_user, title="Genuine Research That Must Survive",
        visibility="Public", published=True, tags=["real"],
    )
    real_org = None
    from services.organization_service import create_organization
    real_org = create_organization(
        session, real_user, name="Genuine Research Organization",
        org_type="Independent Research Group", description="A real test organization.",
    )
    seed_demo_data(session)
    result = remove_demo_data(session)
    assert result["removed_repositories"] == 7
    assert session.scalar(select(func.count()).select_from(Repository).where(
        Repository.is_demo.is_(True))) == 0
    assert session.get(Repository, real_repo.id) is not None
    assert session.get(Organization, real_org.id) is not None
    assert session.scalar(select(func.count()).select_from(User).where(
        User.username.like("demo_%"))) == 0
    assert session.get(User, real_user.id) is not None
