"""Revision history, assistant retrieval, researcher profiles and organizations."""
from __future__ import annotations

import pytest

from core.validation import ValidationError
from services.assistant_service import answer_question
from services.document_service import upload_document
from services.organization_service import (
    create_organization,
    join_organization,
    list_organizations,
    public_repositories_for_organization,
    set_profile_affiliation,
    update_organization,
)
from services.repository_service import update_repository
from services.researcher_service import (
    get_profile_user,
    list_researchers,
    public_profile_stats,
    public_repositories_for_user,
    update_profile,
)
from services.revision_service import list_revisions, restore_metadata
from support import make_repository


def test_metadata_revision_is_append_only_and_restore_creates_new_revision(session, user):
    repo = make_repository(session, user, title="Revisioned Repository",
                           visibility="Public", published=True)
    update_repository(session, repo, user, changes={"title": "Revisioned Repository Updated"},
                      change_description="Title corrected")
    revisions = list_revisions(session, repo.id)
    assert len(revisions) >= 2
    first_version = min(item.version_number for item in revisions)
    version_count_before = len(revisions)
    restore_metadata(session, repo, first_version, user)
    assert repo.title == "Revisioned Repository"
    revisions_after = list_revisions(session, repo.id)
    assert len(revisions_after) == version_count_before + 1
    assert revisions_after[0].version_number == max(item.version_number for item in revisions_after)


def test_assistant_quotes_public_source_text_and_excludes_private_text(session, user):
    public = make_repository(session, user, title="Public Assistant Source",
                             visibility="Public", published=True)
    private = make_repository(session, user, title="Private Assistant Source",
                              visibility="Private", published=False)
    upload_document(
        session, public, user,
        b"The excavation documented a dark clay layer containing pottery fragments and charcoal. "
        b"Each context was photographed and recorded with stratigraphic coordinates.",
        filename="public_context.txt", mime_type="text/plain",
    )
    upload_document(
        session, private, user,
        b"A secret private context describes unpublished pottery and a hidden excavation.",
        filename="private_context.txt", mime_type="text/plain",
    )
    response = answer_question(session, "What did the excavation document about pottery?")
    assert response.answer_kind != "no_result"
    assert response.passages
    assert {passage.repository_id for passage in response.passages} == {public.id}
    assert "private context" not in response.extract.lower()
    assert response.disclaimer
    empty = answer_question(session, "zzzz nonexistent vocabulary")
    assert empty.answer_kind == "no_result"


def test_organization_membership_affiliation_and_public_repository_link(session, user, other_user):
    org = create_organization(
        session, user, name="Test Research Institute",
        org_type="Research Institute", description="A test organization for automated tests.",
        country="Testland", website="https://example.org", contact_email="org@example.org",
    )
    assert org.created_by == user.id
    assert org.id in {item.id for item in list_organizations(session)}
    with pytest.raises(ValidationError):
        set_profile_affiliation(session, other_user, org.id)
    join_organization(session, org, other_user, role="Collaborator")
    set_profile_affiliation(session, other_user, org.id)
    assert other_user.profile.organization_id == org.id
    repo = make_repository(session, user, title="Organization Public Repository",
                           visibility="Public", published=True)
    repo.organization_id = org.id
    session.flush()
    assert repo.id in {item.id for item in public_repositories_for_organization(session, org)}
    update_organization(session, org, user, {"description": "Updated organization description."})
    assert org.description == "Updated organization description."


def test_researcher_profile_and_public_stats(session, user):
    update_profile(
        session, user, full_name="Dr Test Researcher", bio="A test biography.",
        research_interests="archaeology, stratigraphy", website="https://example.org",
        location="Testland", orcid="0000-0001-2345-678X",
        organization_id=None,
    )
    assert get_profile_user(session, user.username).profile.full_name == "Dr Test Researcher"
    assert user.id in {person.id for person in list_researchers(session, search="archaeology")}
    public = make_repository(session, user, title="Profile Public Repository",
                             visibility="Public", published=True)
    make_repository(session, user, title="DEMONSTRATION — Profile Demo Repository",
                    visibility="Public", published=True, is_demo=True)
    stats = public_profile_stats(session, user)
    assert stats["public_repositories"] == 2
    assert stats["demo_owned_repositories"] == 1
    assert public.id in {repo.id for repo in public_repositories_for_user(session, user.id)}


def test_profile_validation_rejects_bad_orcid_and_website(session, user):
    with pytest.raises(ValidationError):
        update_profile(
            session, user, full_name="Name", bio="", research_interests="",
            website="not-a-url", location="", orcid="", organization_id=None,
        )
    with pytest.raises(ValidationError):
        update_profile(
            session, user, full_name="Name", bio="", research_interests="",
            website="", location="", orcid="1234", organization_id=None,
        )
