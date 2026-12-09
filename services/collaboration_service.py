"""Contribution proposals, review decisions, discussions and moderation."""
from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from config.constants import MAX_COMMENT, PROPOSAL_TYPES
from core.permissions import (
    can_edit_repository,
    can_moderate,
    can_review_proposals,
    can_view_repository,
    require,
)
from core.utilities import utcnow
from core.validation import ValidationError, clean_text, validate_title
from database.models import (
    ContentReport,
    ContributionProposal,
    Discussion,
    DiscussionComment,
    ProposalReview,
    Repository,
    User,
)
from services.notification_service import notify


# ---------------------------------------------------------------------------
# Contribution proposals
# ---------------------------------------------------------------------------

def create_proposal(
    session: Session,
    repository: Repository,
    contributor: User,
    *,
    title: str,
    description: str,
    proposal_type: str,
    proposed_changes: str,
) -> ContributionProposal:
    if not can_view_repository(session, contributor, repository):
        raise PermissionError("You do not have access to this repository.")
    title = validate_title(title, "Proposal title")
    if proposal_type not in PROPOSAL_TYPES:
        raise ValidationError("Choose a valid proposal type.")
    if len(clean_text(description, max_length=20000)) < 10:
        raise ValidationError("Describe the proposed contribution in at least 10 characters.")
    proposal = ContributionProposal(
        repository_id=repository.id,
        contributor_id=contributor.id,
        title=title,
        description=clean_text(description, max_length=20000),
        proposal_type=proposal_type,
        proposed_changes=clean_text(proposed_changes, max_length=20000),
        status="Open",
    )
    session.add(proposal)
    session.flush()
    for owner_id in {repository.owner_id}:
        notify(session, owner_id, title="New contribution proposal",
               message=f"{contributor.username} proposed “{title}” for “{repository.title}”.",
               link=f"repo:{repository.id}:proposals", kind="review")
    session.flush()
    return proposal


def list_proposals(session: Session, repository: Repository, include_closed: bool = True) -> list[ContributionProposal]:
    stmt = select(ContributionProposal).where(ContributionProposal.repository_id == repository.id)
    if not include_closed:
        stmt = stmt.where(ContributionProposal.status.in_(["Open", "Changes Requested"]))
    return list(session.scalars(stmt.options(
        selectinload(ContributionProposal.contributor),
        selectinload(ContributionProposal.reviews).selectinload(ProposalReview.reviewer),
    ).order_by(ContributionProposal.created_at.desc())).all())


def review_proposal(
    session: Session,
    proposal: ContributionProposal,
    reviewer: User,
    *,
    decision: str,
    comment: str,
) -> ProposalReview:
    repository = proposal.repository
    require(can_review_proposals(session, reviewer, repository),
            "Only repository editors or administrators may review proposals.")
    if proposal.contributor_id == reviewer.id and not can_moderate(reviewer):
        raise PermissionError("You cannot review your own proposal.")
    if proposal.status in {"Accepted", "Rejected"}:
        raise ValidationError("This proposal has already received a final decision.")
    decision_map = {
        "Comment": None,
        "Request Changes": "Changes Requested",
        "Accept": "Accepted",
        "Reject": "Rejected",
    }
    if decision not in decision_map:
        raise ValidationError("Invalid review decision.")
    comment = clean_text(comment, max_length=MAX_COMMENT)
    if decision in {"Request Changes", "Reject", "Accept"} and len(comment) < 3:
        raise ValidationError("Add a short decision note for the contributor.")
    review = ProposalReview(
        proposal_id=proposal.id, reviewer_id=reviewer.id,
        decision=decision, comment=comment,
    )
    session.add(review)
    new_status = decision_map[decision]
    if new_status:
        proposal.status = new_status
        proposal.decided_by = reviewer.id
        proposal.decided_at = utcnow()
    notify(session, proposal.contributor_id, title=f"Proposal {proposal.status.lower()}",
           message=f"{reviewer.username} reviewed “{proposal.title}”: {decision}. {comment[:240]}",
           link=f"repo:{repository.id}:proposals", kind="review")
    session.flush()
    return review


# ---------------------------------------------------------------------------
# Discussions
# ---------------------------------------------------------------------------

def create_discussion(
    session: Session,
    author: User,
    *,
    title: str,
    body: str,
    repository: Repository | None = None,
    is_question: bool = False,
) -> Discussion:
    if repository is not None and not can_view_repository(session, author, repository):
        # Draft/private repositories remain invisible until the author can view.
        raise PermissionError("You cannot start a discussion in this repository.")
    title = validate_title(title, "Discussion title")
    body = clean_text(body, max_length=MAX_COMMENT)
    if len(body) < 5:
        raise ValidationError("Add a question or opening message.")
    discussion = Discussion(
        repository_id=repository.id if repository else None,
        author_id=author.id,
        title=title,
        body=body,
        is_question=is_question,
        status="Open",
    )
    session.add(discussion)
    session.flush()
    if repository:
        notify(session, repository.owner_id, title="New research discussion",
               message=f"{author.username} started “{title}”.",
               link=f"repo:{repository.id}:discussions", kind="discussion")
    session.flush()
    return discussion


def can_view_discussion(session: Session, user: User | None, discussion: Discussion) -> bool:
    if discussion.repository is not None:
        return can_view_repository(session, user, discussion.repository) and discussion.repository.visibility in {"Public", "Private"}
    return True


def can_manage_discussion(session: Session, user: User | None, discussion: Discussion) -> bool:
    """Author, repository editor or moderator: status and lock controls."""
    if user is None:
        return False
    allowed = user.id == discussion.author_id or can_moderate(user)
    if discussion.repository is not None:
        allowed = allowed or can_edit_repository(session, user, discussion.repository)
    return bool(allowed)


def can_moderate_discussion(session: Session, user: User | None, discussion: Discussion) -> bool:
    """Repository editor or moderator: comment hiding and thread moderation."""
    if user is None:
        return False
    allowed = can_moderate(user)
    if discussion.repository is not None:
        allowed = allowed or can_edit_repository(session, user, discussion.repository)
    return bool(allowed)


def get_discussion(session: Session, discussion_id: int) -> Discussion | None:
    return session.scalar(select(Discussion).options(
        selectinload(Discussion.author),
        selectinload(Discussion.repository),
        selectinload(Discussion.comments).selectinload(DiscussionComment.author),
        selectinload(Discussion.comments).selectinload(DiscussionComment.replies).selectinload(DiscussionComment.author),
    ).where(Discussion.id == discussion_id))


def list_discussions(
    session: Session,
    *,
    repository_id: int | None = None,
    user: User | None = None,
    search: str = "",
    limit: int = 30,
) -> list[Discussion]:
    stmt = select(Discussion).options(
        selectinload(Discussion.author),
        selectinload(Discussion.repository),
        selectinload(Discussion.comments),
    )
    if repository_id is not None:
        stmt = stmt.where(Discussion.repository_id == repository_id)
    else:
        # General discussions plus public repository discussions.
        public_repo_ids = select(Repository.id).where(
            Repository.visibility == "Public", Repository.publication_status == "Published",
            Repository.is_deleted.is_(False))
        stmt = stmt.where(or_(Discussion.repository_id.is_(None),
                              Discussion.repository_id.in_(public_repo_ids)))
    if search:
        pattern = f"%{search.strip()[:120]}%"
        stmt = stmt.where(or_(Discussion.title.ilike(pattern), Discussion.body.ilike(pattern)))
    return list(session.scalars(stmt.order_by(Discussion.updated_at.desc()).limit(limit)).all())


def add_comment(
    session: Session,
    discussion: Discussion,
    author: User,
    body: str,
    *,
    parent_id: int | None = None,
) -> DiscussionComment:
    if discussion.is_locked:
        raise ValidationError("This discussion is locked.")
    if discussion.repository is not None and not can_view_repository(session, author, discussion.repository):
        raise PermissionError("You do not have access to this discussion.")
    body = clean_text(body, max_length=MAX_COMMENT)
    if len(body) < 2:
        raise ValidationError("Write a comment before posting.")
    parent = None
    if parent_id:
        parent = session.get(DiscussionComment, parent_id)
        if parent is None or parent.discussion_id != discussion.id:
            raise ValidationError("Invalid reply target.")
    comment = DiscussionComment(
        discussion_id=discussion.id, author_id=author.id,
        parent_id=parent.id if parent else None, body=body,
    )
    session.add(comment)
    discussion.updated_at = utcnow()
    recipients = {discussion.author_id}
    if discussion.repository:
        recipients.add(discussion.repository.owner_id)
    if parent:
        recipients.add(parent.author_id)
    recipients.discard(author.id)
    for recipient in recipients:
        notify(session, recipient, title="New discussion reply",
               message=f"{author.username} replied in “{discussion.title}”.",
               link=f"discussion:{discussion.id}", kind="discussion")
    session.flush()
    return comment


def accept_answer(session: Session, discussion: Discussion, comment: DiscussionComment, actor: User) -> None:
    if not discussion.is_question:
        raise ValidationError("Only research questions can accept an answer.")
    require(can_manage_discussion(session, actor, discussion),
            "Only the question author, repository editor or a moderator can accept an answer.")
    if comment.discussion_id != discussion.id:
        raise ValidationError("This answer does not belong to the discussion.")
    for existing in discussion.comments:
        existing.is_accepted = False
    comment.is_accepted = True
    discussion.status = "Answered"
    notify(session, comment.author_id, title="Your answer was accepted",
           message=f"Your answer to “{discussion.title}” was accepted.",
           link=f"discussion:{discussion.id}", kind="discussion")
    session.flush()


def set_discussion_status(session: Session, discussion: Discussion, actor: User, status: str) -> None:
    require(can_manage_discussion(session, actor, discussion),
            "You cannot change this discussion's status.")
    if status not in {"Open", "Answered", "Closed"}:
        raise ValidationError("Invalid discussion status.")
    discussion.status = status
    session.flush()


def set_discussion_locked(session: Session, discussion: Discussion, actor: User, locked: bool) -> None:
    require(can_manage_discussion(session, actor, discussion),
            "You cannot lock or unlock this discussion.")
    discussion.is_locked = bool(locked)
    session.flush()


def moderate_comment(session: Session, comment: DiscussionComment, actor: User, hide: bool) -> None:
    discussion = comment.discussion
    require(can_moderate_discussion(session, actor, discussion),
            "Only repository editors or moderators can hide comments.")
    comment.is_hidden = hide
    session.flush()


def report_content(
    session: Session,
    reporter: User,
    *,
    entity_type: str,
    entity_id: int,
    reason: str,
) -> ContentReport:
    if entity_type not in {"discussion", "comment"}:
        raise ValidationError("Invalid report target.")
    reason = clean_text(reason, max_length=1000)
    if len(reason) < 5:
        raise ValidationError("Describe the problem in at least 5 characters.")
    existing = session.scalar(select(ContentReport.id).where(
        ContentReport.reporter_id == reporter.id,
        ContentReport.entity_type == entity_type,
        ContentReport.entity_id == entity_id,
        ContentReport.status == "Open",
    ))
    if existing:
        raise ValidationError("You already have an open report for this content.")
    report = ContentReport(
        reporter_id=reporter.id, entity_type=entity_type,
        entity_id=entity_id, reason=reason,
    )
    session.add(report)
    session.flush()
    moderators = session.scalars(select(User).where(User.role.in_(["moderator", "administrator"]))).all()
    for mod in moderators:
        notify(session, mod.id, title="Content report submitted",
               message=f"A {entity_type} was reported for review.",
               link="settings:moderation", kind="moderation")
    session.flush()
    return report


def list_reports(session: Session, status: str = "Open") -> list[ContentReport]:
    stmt = select(ContentReport).options(selectinload(ContentReport.reporter))
    if status:
        stmt = stmt.where(ContentReport.status == status)
    return list(session.scalars(stmt.order_by(ContentReport.created_at.desc())).all())


def resolve_report(session: Session, report: ContentReport, actor: User, resolution: str) -> None:
    require(can_moderate(actor), "Only moderators or administrators can resolve reports.")
    if resolution not in {"Resolved", "Dismissed"}:
        raise ValidationError("Invalid resolution.")
    report.status = resolution
    report.resolved_by = actor.id
    report.resolved_at = utcnow()
    notify(session, report.reporter_id, title="Report reviewed",
           message=f"Your content report was {resolution.lower()}.",
           link="", kind="moderation")
    session.flush()
