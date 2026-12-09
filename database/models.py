"""Normalized OMNILOGY schema.

Files live on disk; only metadata and extracted text live in SQLite. All
research records are mutable only through service functions that add revisions.
"""
from __future__ import annotations


from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, relationship

from config.constants import REVIEW_STATUSES, ROLES
from core.utilities import new_uuid, utcnow


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String(64), nullable=False, unique=True, index=True)
    email = Column(String(255), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="researcher", index=True)
    is_active = Column(Boolean, nullable=False, default=True)
    email_verified = Column(Boolean, nullable=False, default=False)
    session_version = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    last_login_at = Column(DateTime, nullable=True)

    __table_args__ = (
        CheckConstraint(f"role IN ({','.join(repr(r) for r in ROLES)})", name="ck_user_role"),
        Index("ix_users_role_active", "role", "is_active"),
        Index("uq_users_username_lower", func.lower(username), unique=True),
        Index("uq_users_email_lower", func.lower(email), unique=True),
    )

    profile = relationship("UserProfile", back_populates="user", uselist=False,
                           cascade="all, delete-orphan")
    owned_repositories = relationship("Repository", back_populates="owner",
                                      foreign_keys="Repository.owner_id")
    memberships = relationship("OrganizationMember", back_populates="user",
                               cascade="all, delete-orphan")
    contributions = relationship("ResearchContribution", back_populates="contributor",
                                 foreign_keys="ResearchContribution.contributor_id")


class UserProfile(Base):
    __tablename__ = "user_profiles"
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    full_name = Column(String(160), nullable=False, default="")
    bio = Column(Text, nullable=False, default="")
    research_interests = Column(Text, nullable=False, default="")
    website = Column(String(500), nullable=False, default="")
    location = Column(String(180), nullable=False, default="")
    avatar_path = Column(String(500), nullable=True)
    orcid = Column(String(40), nullable=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="profile")
    organization = relationship("Organization", foreign_keys=[organization_id])


class Organization(Base):
    __tablename__ = "organizations"
    id = Column(Integer, primary_key=True)
    name = Column(String(220), nullable=False, unique=True, index=True)
    slug = Column(String(120), nullable=False, unique=True, index=True)
    org_type = Column(String(80), nullable=False, index=True)
    description = Column(Text, nullable=False, default="")
    country = Column(String(120), nullable=False, default="")
    website = Column(String(500), nullable=False, default="")
    contact_email = Column(String(255), nullable=False, default="")
    verified = Column(Boolean, nullable=False, default=False)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    is_demo = Column(Boolean, nullable=False, default=False)

    members = relationship("OrganizationMember", back_populates="organization",
                           cascade="all, delete-orphan")
    repositories = relationship("Repository", back_populates="organization")


class OrganizationMember(Base):
    __tablename__ = "organization_members"
    __table_args__ = (UniqueConstraint("organization_id", "user_id", name="uq_org_user"),)
    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(60), nullable=False, default="Member")
    joined_at = Column(DateTime, nullable=False, default=utcnow)
    organization = relationship("Organization", back_populates="members")
    user = relationship("User", back_populates="memberships")


class Repository(Base):
    __tablename__ = "repositories"
    __table_args__ = (
        Index("ix_repo_discovery", "visibility", "publication_status", "is_deleted"),
        Index("ix_repo_domain", "domain", "publication_status"),
    )
    id = Column(Integer, primary_key=True)
    uuid = Column(String(36), nullable=False, unique=True, default=new_uuid, index=True)
    slug = Column(String(120), nullable=False, unique=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True,
                             index=True)
    title = Column(String(220), nullable=False, index=True)
    description = Column(Text, nullable=False, default="")
    domain = Column(String(80), nullable=False, index=True)
    subcategory = Column(String(100), nullable=False, default="")
    visibility = Column(String(16), nullable=False, default="Private", index=True)
    publication_status = Column(String(16), nullable=False, default="Draft", index=True)
    license = Column(String(80), nullable=False, default="CC BY 4.0")
    language = Column(String(40), nullable=False, default="English")
    location_name = Column(String(255), nullable=False, default="")
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    fork_of_id = Column(Integer, ForeignKey("repositories.id", ondelete="SET NULL"), nullable=True)
    is_demo = Column(Boolean, nullable=False, default=False, index=True)
    is_deleted = Column(Boolean, nullable=False, default=False)
    deleted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow, index=True)
    published_at = Column(DateTime, nullable=True)
    archived_at = Column(DateTime, nullable=True)

    owner = relationship("User", back_populates="owned_repositories", foreign_keys=[owner_id])
    organization = relationship("Organization", back_populates="repositories")
    collaborators = relationship("RepositoryCollaborator", back_populates="repository",
                                  cascade="all, delete-orphan")
    contributions = relationship("ResearchContribution", back_populates="repository",
                                  cascade="all, delete-orphan")
    documents = relationship("ResearchDocument", back_populates="repository",
                              cascade="all, delete-orphan")
    tag_links = relationship("RepositoryTag", back_populates="repository", cascade="all, delete-orphan")
    tags = relationship("Tag", secondary="repository_tags", viewonly=True)
    revisions = relationship("Revision", back_populates="repository", cascade="all, delete-orphan")
    discussions = relationship("Discussion", back_populates="repository", cascade="all, delete-orphan")
    proposals = relationship("ContributionProposal", back_populates="repository",
                              cascade="all, delete-orphan")
    locations = relationship("ResearchLocation", back_populates="repository",
                             cascade="all, delete-orphan")
    fork_of = relationship("Repository", remote_side=[id], foreign_keys=[fork_of_id])


class RepositoryCollaborator(Base):
    __tablename__ = "repository_collaborators"
    __table_args__ = (UniqueConstraint("repository_id", "user_id", name="uq_repo_collaborator"),)
    id = Column(Integer, primary_key=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(40), nullable=False, default="Contributor")
    added_at = Column(DateTime, nullable=False, default=utcnow)
    repository = relationship("Repository", back_populates="collaborators")
    user = relationship("User")


class ResearchContribution(Base):
    __tablename__ = "research_contributions"
    __table_args__ = (
        CheckConstraint(
            f"review_status IN ({','.join(repr(s) for s in REVIEW_STATUSES)})",
            name="ck_contribution_review_status",
        ),
        Index("ix_contribution_review", "repository_id", "review_status"),
    )
    id = Column(Integer, primary_key=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    contributor_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    title = Column(String(220), nullable=False, index=True)
    contribution_type = Column(String(80), nullable=False, index=True)
    category = Column(String(80), nullable=False, index=True)
    description = Column(Text, nullable=False, default="")
    research_date = Column(String(80), nullable=False, default="")
    sources = Column(Text, nullable=False, default="")
    provenance = Column(Text, nullable=False, default="")
    rights_license = Column(String(80), nullable=False, default="CC BY 4.0")
    visibility = Column(String(16), nullable=False, default="Public")
    review_status = Column(String(32), nullable=False, default="Unverified")
    is_demo = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    repository = relationship("Repository", back_populates="contributions")
    contributor = relationship("User", back_populates="contributions", foreign_keys=[contributor_id])
    tag_links = relationship("ContributionTag", back_populates="contribution",
                             cascade="all, delete-orphan")
    tags = relationship("Tag", secondary="contribution_tags", viewonly=True)


class ResearchDocument(Base):
    __tablename__ = "research_documents"
    __table_args__ = (
        Index("ix_document_hash", "sha256"),
        Index("ix_document_repo_current", "repository_id", "is_current"),
    )
    id = Column(Integer, primary_key=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    contribution_id = Column(Integer, ForeignKey("research_contributions.id", ondelete="SET NULL"), nullable=True,
                             index=True)
    uploaded_by = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False)
    relative_path = Column(String(500), nullable=False, unique=True)
    extension = Column(String(16), nullable=False)
    mime_type = Column(String(160), nullable=False, default="application/octet-stream")
    size_bytes = Column(Integer, nullable=False, default=0)
    sha256 = Column(String(64), nullable=False, default="", index=True)
    description = Column(String(500), nullable=False, default="")
    is_current = Column(Boolean, nullable=False, default=True)
    version_number = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    repository = relationship("Repository", back_populates="documents")
    contribution = relationship("ResearchContribution")
    uploader = relationship("User")
    extraction = relationship("DocumentExtraction", back_populates="document", uselist=False,
                              cascade="all, delete-orphan")
    revision_files = relationship("RevisionFile", back_populates="document")


class DocumentExtraction(Base):
    __tablename__ = "document_extractions"
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("research_documents.id", ondelete="CASCADE"),
                         nullable=False, unique=True, index=True)
    text = Column(Text, nullable=False, default="")
    char_count = Column(Integer, nullable=False, default=0)
    page_count = Column(Integer, nullable=True)
    method = Column(String(40), nullable=False, default="local")
    status = Column(String(30), nullable=False, default="complete")
    error_message = Column(String(500), nullable=True)
    extracted_at = Column(DateTime, nullable=False, default=utcnow)
    document = relationship("ResearchDocument", back_populates="extraction")


class Tag(Base):
    __tablename__ = "tags"
    id = Column(Integer, primary_key=True)
    name = Column(String(60), nullable=False, unique=True, index=True)
    slug = Column(String(80), nullable=False, unique=True, index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    repository_links = relationship("RepositoryTag", back_populates="tag", cascade="all, delete-orphan")
    contribution_links = relationship("ContributionTag", back_populates="tag", cascade="all, delete-orphan")


class RepositoryTag(Base):
    __tablename__ = "repository_tags"
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), primary_key=True)
    tag_id = Column(Integer, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)
    repository = relationship("Repository", back_populates="tag_links")
    tag = relationship("Tag", back_populates="repository_links")


class ContributionTag(Base):
    __tablename__ = "contribution_tags"
    contribution_id = Column(Integer, ForeignKey("research_contributions.id", ondelete="CASCADE"), primary_key=True)
    tag_id = Column(Integer, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)
    contribution = relationship("ResearchContribution", back_populates="tag_links")
    tag = relationship("Tag", back_populates="contribution_links")


class Revision(Base):
    __tablename__ = "revisions"
    __table_args__ = (UniqueConstraint("repository_id", "version_number", name="uq_revision_version"),)
    id = Column(Integer, primary_key=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    entity_type = Column(String(40), nullable=False, default="repository")
    entity_id = Column(Integer, nullable=True)
    change_description = Column(String(500), nullable=False, default="")
    previous_metadata = Column(Text, nullable=False, default="{}")
    new_metadata = Column(Text, nullable=False, default="{}")
    file_manifest = Column(Text, nullable=False, default="[]")
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    repository = relationship("Repository", back_populates="revisions")
    creator = relationship("User")
    files = relationship("RevisionFile", back_populates="revision", cascade="all, delete-orphan")


class RevisionFile(Base):
    __tablename__ = "revision_files"
    id = Column(Integer, primary_key=True)
    revision_id = Column(Integer, ForeignKey("revisions.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("research_documents.id", ondelete="SET NULL"), nullable=True)
    filename = Column(String(255), nullable=False)
    sha256 = Column(String(64), nullable=False, default="")
    action = Column(String(30), nullable=False, default="snapshot")
    revision = relationship("Revision", back_populates="files")
    document = relationship("ResearchDocument", back_populates="revision_files")


class Fork(Base):
    __tablename__ = "forks"
    id = Column(Integer, primary_key=True)
    original_repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    forked_repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False,
                                  unique=True)
    forked_by = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    attribution = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, nullable=False, default=utcnow)
    original = relationship("Repository", foreign_keys=[original_repository_id])
    forked_repository = relationship("Repository", foreign_keys=[forked_repository_id])
    forker = relationship("User")


class ContributionProposal(Base):
    __tablename__ = "contribution_proposals"
    id = Column(Integer, primary_key=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    contributor_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    title = Column(String(220), nullable=False)
    description = Column(Text, nullable=False, default="")
    proposal_type = Column(String(60), nullable=False, index=True)
    proposed_changes = Column(Text, nullable=False, default="")
    status = Column(String(32), nullable=False, default="Open", index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    decided_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    repository = relationship("Repository", back_populates="proposals")
    contributor = relationship("User", foreign_keys=[contributor_id])
    decider = relationship("User", foreign_keys=[decided_by])
    reviews = relationship("ProposalReview", back_populates="proposal", cascade="all, delete-orphan")


class ProposalReview(Base):
    __tablename__ = "proposal_reviews"
    id = Column(Integer, primary_key=True)
    proposal_id = Column(Integer, ForeignKey("contribution_proposals.id", ondelete="CASCADE"), nullable=False,
                         index=True)
    reviewer_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    decision = Column(String(40), nullable=False)
    comment = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, nullable=False, default=utcnow)
    proposal = relationship("ContributionProposal", back_populates="reviews")
    reviewer = relationship("User")


class Discussion(Base):
    __tablename__ = "discussions"
    id = Column(Integer, primary_key=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=True, index=True)
    author_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(220), nullable=False)
    body = Column(Text, nullable=False, default="")
    is_question = Column(Boolean, nullable=False, default=False)
    status = Column(String(24), nullable=False, default="Open", index=True)
    is_locked = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    repository = relationship("Repository", back_populates="discussions")
    author = relationship("User")
    comments = relationship("DiscussionComment", back_populates="discussion",
                            cascade="all, delete-orphan", order_by="DiscussionComment.created_at")


class DiscussionComment(Base):
    __tablename__ = "discussion_comments"
    id = Column(Integer, primary_key=True)
    discussion_id = Column(Integer, ForeignKey("discussions.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    parent_id = Column(Integer, ForeignKey("discussion_comments.id", ondelete="CASCADE"), nullable=True)
    body = Column(Text, nullable=False)
    is_accepted = Column(Boolean, nullable=False, default=False)
    is_hidden = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    discussion = relationship("Discussion", back_populates="comments")
    author = relationship("User")
    replies = relationship("DiscussionComment", back_populates="parent")
    parent = relationship("DiscussionComment", back_populates="replies", remote_side=[id])


class Entity(Base):
    __tablename__ = "entities"
    id = Column(Integer, primary_key=True)
    name = Column(String(220), nullable=False, index=True)
    entity_type = Column(String(60), nullable=False, index=True)
    description = Column(Text, nullable=False, default="")
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="SET NULL"), nullable=True, index=True)
    source = Column(String(300), nullable=False, default="User-proposed")
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_demo = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    repository = relationship("Repository")


class EntityRelationship(Base):
    __tablename__ = "entity_relationships"
    __table_args__ = (
        UniqueConstraint("source_entity_id", "target_entity_id", "relationship_type", name="uq_entity_relationship"),
    )
    id = Column(Integer, primary_key=True)
    source_entity_id = Column(Integer, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False, index=True)
    target_entity_id = Column(Integer, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False, index=True)
    relationship_type = Column(String(60), nullable=False, index=True)
    description = Column(Text, nullable=False, default="")
    source_note = Column(String(500), nullable=False, default="")
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_demo = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    source_entity = relationship("Entity", foreign_keys=[source_entity_id])
    target_entity = relationship("Entity", foreign_keys=[target_entity_id])


class MuseumCollection(Base):
    __tablename__ = "museum_collections"
    id = Column(Integer, primary_key=True)
    name = Column(String(220), nullable=False, unique=True, index=True)
    slug = Column(String(120), nullable=False, unique=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True)
    description = Column(Text, nullable=False, default="")
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_demo = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    organization = relationship("Organization")
    objects = relationship("MuseumObject", back_populates="collection", cascade="all, delete-orphan")


class MuseumObject(Base):
    __tablename__ = "museum_objects"
    id = Column(Integer, primary_key=True)
    collection_id = Column(Integer, ForeignKey("museum_collections.id", ondelete="CASCADE"), nullable=False,
                           index=True)
    title = Column(String(220), nullable=False, index=True)
    description = Column(Text, nullable=False, default="")
    object_category = Column(String(80), nullable=False, index=True)
    context = Column(Text, nullable=False, default="")
    current_repository = Column(String(255), nullable=False, default="")
    physical_location = Column(String(255), nullable=False, default="")
    creator_source = Column(String(255), nullable=False, default="")
    date_provenance = Column(String(255), nullable=False, default="")
    rights = Column(String(255), nullable=False, default="")
    related_repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="SET NULL"), nullable=True)
    image_document_id = Column(Integer, ForeignKey("research_documents.id", ondelete="SET NULL"), nullable=True)
    image_relative_path = Column(String(500), nullable=True)
    image_filename = Column(String(255), nullable=True)
    image_mime = Column(String(160), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_demo = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    collection = relationship("MuseumCollection", back_populates="objects")
    related_repository = relationship("Repository")
    image_document = relationship("ResearchDocument")
    attachments = relationship("MuseumAttachment", back_populates="museum_object",
                               cascade="all, delete-orphan")


class MuseumAttachment(Base):
    """Downloadable museum media such as scans, video or 3D models."""
    __tablename__ = "museum_attachments"
    id = Column(Integer, primary_key=True)
    museum_object_id = Column(Integer, ForeignKey("museum_objects.id", ondelete="CASCADE"),
                              nullable=False, index=True)
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False)
    relative_path = Column(String(500), nullable=False, unique=True)
    mime_type = Column(String(160), nullable=False, default="application/octet-stream")
    size_bytes = Column(Integer, nullable=False, default=0)
    sha256 = Column(String(64), nullable=False, default="")
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    museum_object = relationship("MuseumObject", back_populates="attachments")


class Bookmark(Base):
    __tablename__ = "bookmarks"
    __table_args__ = (UniqueConstraint("user_id", "repository_id", name="uq_bookmark_user_repo"),)
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    user = relationship("User")
    repository = relationship("Repository")


class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(40), nullable=False, default="info")
    title = Column(String(220), nullable=False)
    message = Column(Text, nullable=False, default="")
    link = Column(String(500), nullable=False, default="")
    is_read = Column(Boolean, nullable=False, default=False, index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    user = relationship("User")


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(80), nullable=False, index=True)
    entity_type = Column(String(60), nullable=False, default="")
    entity_id = Column(Integer, nullable=True)
    details = Column(String(1000), nullable=False, default="")
    ip_address = Column(String(80), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    user = relationship("User")


class ResearchLocation(Base):
    __tablename__ = "research_locations"
    id = Column(Integer, primary_key=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    place_type = Column(String(60), nullable=False, default="Other")
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    description = Column(String(500), nullable=False, default="")
    repository = relationship("Repository", back_populates="locations")


class SchemaMeta(Base):
    __tablename__ = "schema_meta"
    key = Column(String(80), primary_key=True)
    value = Column(String(255), nullable=False)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class ContentReport(Base):
    """Moderation reports for discussions, comments and other public content."""
    __tablename__ = "content_reports"
    id = Column(Integer, primary_key=True)
    reporter_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    entity_type = Column(String(40), nullable=False, index=True)
    entity_id = Column(Integer, nullable=False, index=True)
    reason = Column(String(1000), nullable=False)
    status = Column(String(24), nullable=False, default="Open", index=True)
    resolved_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolution_note = Column(String(1000), nullable=False, default="")
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    resolved_at = Column(DateTime, nullable=True)
    reporter = relationship("User", foreign_keys=[reporter_id])
    resolver = relationship("User", foreign_keys=[resolved_by])


class AuthToken(Base):
    """Single-use, hashed tokens for email verification and password reset."""
    __tablename__ = "auth_tokens"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    purpose = Column(String(32), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    used_at = Column(DateTime, nullable=True)
    request_ip = Column(String(80), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User")


class LoginAttempt(Base):
    """Authentication attempts used for database-backed rate limiting."""
    __tablename__ = "login_attempts"
    id = Column(Integer, primary_key=True)
    identity_hash = Column(String(64), nullable=False, index=True)
    ip_address = Column(String(80), nullable=True, index=True)
    successful = Column(Boolean, nullable=False, default=False)
    attempted_at = Column(DateTime, nullable=False, default=utcnow, index=True)

