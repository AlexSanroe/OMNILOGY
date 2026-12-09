"""Repository permissions, private isolation and lifecycle tests."""
from __future__ import annotations

import pytest

from core.permissions import (
    can_delete_repository,
    can_edit_repository,
    can_view_repository,
    is_administrator,
)
from core.validation import ValidationError
from services.repository_service import (
    add_collaborator,
    bookmark_status,
    create_repository,
    delete_repository,
    fork_repository,
    get_repository,
    list_repositories,
    remove_collaborator,
    set_publication_status,
    set_visibility,
    toggle_bookmark,
    user_repositories,
)
from support import make_repository


def test_equator_and_prime_meridian_coordinates_are_preserved(session, user):
    repo = create_repository(
        session, user, title="Zero Coordinate Research",
        description="A repository documented at exactly zero latitude and longitude.",
        domain="Archaeology", latitude=0.0, longitude=0.0,
        location_name="Null Island reference point",
    )
    assert repo.latitude == 0.0
    assert repo.longitude == 0.0
    assert repo.location_name == "Null Island reference point"


def test_private_draft_is_never_returned_by_public_discovery(session, user, other_user):
    repo = make_repository(session, user, title="Private Draft Study")
    published = make_repository(session, user, title="Public Published Study",
                                visibility="Public", published=True)
    results, total = list_repositories(session)
    ids = {item.id for item in results}
    assert repo.id not in ids
    assert published.id in ids
    assert total == 1
    assert can_view_repository(session, user, repo) is True
    assert can_view_repository(session, other_user, repo) is False
    assert can_view_repository(session, None, repo) is False


def test_public_repository_requires_public_visibility_before_publishing(session, user):
    private_repo = make_repository(session, user, title="Cannot Publish Yet")
    with pytest.raises(ValidationError):
        set_publication_status(session, private_repo, user, "Published")
    assert private_repo.publication_status == "Draft"


def test_setting_private_unpublishes_public_repository(session, user):
    repo = make_repository(session, user, title="Public Then Private",
                           visibility="Public", published=True)
    assert repo.publication_status == "Published"
    set_visibility(session, repo, user, "Private")
    assert repo.visibility == "Private"
    assert repo.publication_status == "Draft"
    results, total = list_repositories(session)
    assert total == 0 and results == []


def test_collaborator_can_edit_and_is_visible_only_to_workspace(session, user, other_user):
    repo = make_repository(session, user, title="Collaborative Research")
    assert can_edit_repository(session, other_user, repo) is False
    add_collaborator(session, repo, user, other_user, role="Co-investigator")
    assert can_edit_repository(session, other_user, repo) is True
    mine = user_repositories(session, other_user)
    assert repo.id in {item.id for item in mine}
    remove_collaborator(session, repo, user, other_user.id)
    assert can_edit_repository(session, other_user, repo) is False


def test_bookmark_toggle_is_idempotent_per_user(session, user):
    repo = make_repository(session, user, title="Bookmark Test", visibility="Public", published=True)
    assert bookmark_status(session, user, repo.id) is False
    assert toggle_bookmark(session, user, repo.id) is True
    assert bookmark_status(session, user, repo.id) is True
    assert toggle_bookmark(session, user, repo.id) is False
    assert bookmark_status(session, user, repo.id) is False


def test_delete_requires_exact_title_and_preserves_row(session, user):
    repo = make_repository(session, user, title="Deletion Test Record")
    with pytest.raises(ValidationError):
        delete_repository(session, repo, user, "wrong title")
    delete_repository(session, repo, user, "Deletion Test Record")
    assert repo.is_deleted is True
    assert get_repository(session, repository_id=repo.id) is None
    assert get_repository(session, repository_id=repo.id, include_deleted=True) is not None
    assert repo.id not in {item.id for item in user_repositories(session, user)}


def test_fork_copies_public_research_as_private_draft_with_attribution(session, user, other_user):
    from sqlalchemy import select
    from database.models import Fork

    original = make_repository(session, user, title="Original Public Study",
                               visibility="Public", published=True, tags=["original"])
    fork = fork_repository(session, original, other_user, new_title="Independent Fork")
    assert fork.owner_id == other_user.id
    assert fork.visibility == "Private"
    assert fork.publication_status == "Draft"
    assert fork.fork_of_id == original.id
    record = session.scalar(select(Fork).where(Fork.forked_repository_id == fork.id))
    assert record is not None
    assert record.original_repository_id == original.id
    assert record.forked_by == other_user.id
    assert "Derived from" in record.attribution
    assert fork.title == "Independent Fork"


def test_cannot_fork_private_or_draft_research(session, user, other_user):
    private_repo = make_repository(session, user, title="Private Not Forkable")
    with pytest.raises(PermissionError):
        fork_repository(session, private_repo, other_user, new_title="Invalid Fork")
    public_draft = make_repository(session, user, title="Public Draft Not Forkable",
                                   visibility="Public", published=False)
    with pytest.raises(PermissionError):
        fork_repository(session, public_draft, other_user, new_title="Draft Fork")


def test_administrator_permissions(session, user_factory):
    admin = user_factory("site_admin", role="administrator")
    owner = user_factory("ordinary_owner")
    repo = make_repository(session, owner, title="Administrator Deletion Target")
    assert is_administrator(admin) is True
    assert can_delete_repository(admin, repo) is True
