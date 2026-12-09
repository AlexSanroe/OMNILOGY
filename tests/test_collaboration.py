"""Proposal review, discussions, answers, reports and moderation tests."""
from __future__ import annotations

import pytest

from core.validation import ValidationError
from services.collaboration_service import (
    accept_answer,
    add_comment,
    create_discussion,
    create_proposal,
    get_discussion,
    list_discussions,
    list_proposals,
    list_reports,
    moderate_comment,
    report_content,
    resolve_report,
    review_proposal,
    set_discussion_locked,
)
from support import make_repository


def test_proposal_workflow_is_recorded_and_does_not_change_research(session, user, other_user):
    repo = make_repository(session, user, title="Proposal Target",
                           visibility="Public", published=True)
    original_description = repo.description
    proposal = create_proposal(
        session, repo, other_user,
        title="Add a comparative reference",
        description="A new published reference may be relevant to this repository.",
        proposal_type="New Reference",
        proposed_changes="Please review the attached citation before adding it.",
    )
    assert proposal.status == "Open"
    assert list_proposals(session, repo)[0].id == proposal.id
    review = review_proposal(
        session, proposal, user, decision="Accept",
        comment="Relevant reference; I will add it with a new revision.",
    )
    assert review.decision == "Accept"
    assert proposal.status == "Accepted"
    assert repo.description == original_description


def test_proposal_review_requires_editor_permission_and_self_review_blocked(session, user, other_user):
    repo = make_repository(session, user, title="Review Permission Target",
                           visibility="Public", published=True)
    proposal = create_proposal(
        session, repo, other_user, title="Propose a correction",
        description="This proposes a factual correction to the metadata.",
        proposal_type="Correction", proposed_changes="Change the category label.",
    )
    with pytest.raises(PermissionError):
        review_proposal(session, proposal, other_user, decision="Accept", comment="Self accept")
    owner_proposal = create_proposal(
        session, repo, user, title="Owner correction proposal",
        description="The owner proposes a change but must not self-approve it.",
        proposal_type="Correction", proposed_changes="Revise the category label.",
    )
    with pytest.raises(PermissionError):
        review_proposal(session, owner_proposal, user, decision="Accept",
                        comment="Attempted self approval")
    third = None
    from support import make_user
    third = make_user(session, "third_reviewer")
    with pytest.raises(PermissionError):
        review_proposal(session, proposal, third, decision="Comment", comment="Not an editor")


def test_discussion_comment_and_accepted_answer(session, user, other_user):
    repo = make_repository(session, user, title="Discussion Repository",
                           visibility="Public", published=True)
    discussion = create_discussion(
        session, other_user, title="How should coordinates be recorded?",
        body="This question asks about metadata practice for field coordinates.",
        repository=repo, is_question=True,
    )
    comment = add_comment(session, discussion, user,
                          "Record the coordinate reference system and precision alongside the coordinates.")
    assert discussion.status == "Open"
    accept_answer(session, discussion, comment, other_user)
    assert discussion.status == "Answered"
    assert comment.is_accepted is True
    discussion = get_discussion(session, discussion.id)
    assert len(discussion.comments) == 1
    assert discussion.comments[0].is_accepted is True


def test_only_question_author_or_editor_can_accept_answer(session, user, other_user):
    repo = make_repository(session, user, title="Answer Permission Repository",
                           visibility="Public", published=True)
    author = other_user
    discussion = create_discussion(
        session, author, title="Which field method was used?",
        body="This research question asks for a documented method.",
        repository=repo, is_question=True,
    )
    comment = add_comment(session, discussion, user, "The documented method is described in the field notes.")
    from support import make_user
    outsider = make_user(session, "outsider_user")
    with pytest.raises(PermissionError):
        accept_answer(session, discussion, comment, outsider)
    # The repository owner can accept because they are an editor.
    accept_answer(session, discussion, comment, user)
    assert comment.is_accepted is True


def test_general_discussion_visibility_and_lock(session, user, other_user):
    discussion = create_discussion(
        session, user, title="General metadata discussion",
        body="A general discussion not attached to any repository.",
    )
    assert discussion.id in {item.id for item in list_discussions(session)}
    add_comment(session, discussion, other_user, "A general reply.")
    set_discussion_locked(session, discussion, user, True)
    assert discussion.is_locked is True
    with pytest.raises(PermissionError):
        set_discussion_locked(session, discussion, other_user, False)
    with pytest.raises(ValidationError):
        add_comment(session, discussion, other_user, "This reply should be blocked.")
    set_discussion_locked(session, discussion, user, False)
    assert discussion.is_locked is False
    comment = add_comment(session, discussion, other_user, "A reply after unlocking.")
    assert comment.is_hidden is False


def test_repository_editor_can_lock_and_moderate_discussion(session, user, other_user):
    from support import make_user

    repo = make_repository(session, user, title="Moderated Discussion Repository",
                           visibility="Public", published=True)
    author = make_user(session, "discussion_author")
    outsider = make_user(session, "discussion_outsider")
    discussion = create_discussion(
        session, author, title="Repository-scoped moderation question",
        body="A question attached to a repository with an editor.",
        repository=repo, is_question=True,
    )
    comment = add_comment(session, discussion, outsider, "A comment requiring moderation.")
    with pytest.raises(PermissionError):
        moderate_comment(session, comment, outsider, hide=True)
    moderate_comment(session, comment, user, hide=True)
    assert comment.is_hidden is True
    with pytest.raises(PermissionError):
        set_discussion_locked(session, discussion, outsider, True)
    set_discussion_locked(session, discussion, user, True)
    assert discussion.is_locked is True
    set_discussion_locked(session, discussion, user, False)
    assert discussion.is_locked is False


def test_content_report_and_moderator_resolution(session, user_factory):
    reporter = user_factory("reporting_user")
    moderator = user_factory("site_moderator", role="moderator")
    discussion = create_discussion(session, reporter, title="Report Target Discussion",
                                   body="A discussion that will be reported as a test.")
    report = report_content(
        session, reporter, entity_type="discussion", entity_id=discussion.id,
        reason="Privacy concern requiring moderator review.",
    )
    assert report.status == "Open"
    assert list_reports(session, status="Open")[0].id == report.id
    resolve_report(session, report, moderator, "Resolved")
    assert report.status == "Resolved"
    assert list_reports(session, status="Open") == []


def test_comment_moderation_hides_without_deleting(session, user_factory):
    author = user_factory("comment_author")
    moderator = user_factory("comment_moderator", role="moderator")
    discussion = create_discussion(session, author, title="Moderation Test",
                                   body="A discussion containing a comment to hide.")
    comment = add_comment(session, discussion, author, "A comment that will be hidden by a moderator.")
    moderate_comment(session, comment, moderator, hide=True)
    assert comment.is_hidden is True
    assert comment.body
    moderate_comment(session, comment, moderator, hide=False)
    assert comment.is_hidden is False
