"""Contribution lifecycle, tag resolution, notifications and storage safety tests."""
from __future__ import annotations

import zipfile

import pytest

from config.settings import settings
from core.storage import (
    create_backup,
    read_file_bytes,
    resolve_stored_path,
    save_file,
)
from core.validation import ValidationError
from services.contribution_service import (
    can_view_contribution,
    create_contribution,
    delete_contribution,
    get_contribution,
    list_contributions,
    update_contribution,
)
from services.document_service import upload_document
from services.notification_service import (
    list_notifications,
    mark_all_read,
    notify,
    unread_count,
)
from services.revision_service import list_revisions
from support import make_repository


def _contribution(session, repo, user, **overrides):
    values = dict(
        title="Documented Pottery Assemblage",
        contribution_type="Archaeological Record",
        category="Field Archaeology",
        description="A test record of pottery fragments documented during a fictional survey.",
        sources="Test field notebook, page 4.",
        provenance="Created for automated testing; no real find is represented.",
        tags=["Pottery", "stratigraphy"],
    )
    values.update(overrides)
    return create_contribution(session, repo, user, **values)


def test_contribution_create_update_and_revision_history(session, user):
    repo = make_repository(session, user, title="Contribution History Repository",
                           visibility="Public", published=True)
    contribution = _contribution(session, repo, user)
    assert contribution.contributor_id == user.id
    assert {tag.name for tag in contribution.tags} == {"Pottery", "stratigraphy"}
    assert contribution.review_status == "Unverified"
    update_contribution(
        session, contribution, user,
        changes={"review_status": "Community Reviewed", "tags": ["Pottery", "context"]},
    )
    assert contribution.review_status == "Community Reviewed"
    assert {tag.name for tag in contribution.tags} == {"Pottery", "context"}
    descriptions = [item.change_description for item in list_revisions(session, repo.id)]
    assert any("Contribution added" in text for text in descriptions)
    assert any("Contribution updated" in text for text in descriptions)


def test_private_contribution_is_only_visible_to_repository_editors(session, user, other_user):
    repo = make_repository(session, user, title="Private Contribution Repository",
                           visibility="Public", published=True)
    private = _contribution(session, repo, user, title="Private Evidence Record", visibility="Private")
    public = _contribution(session, repo, user, title="Public Evidence Record")
    assert can_view_contribution(session, user, private) is True
    assert can_view_contribution(session, other_user, private) is False
    assert can_view_contribution(session, other_user, public) is True
    assert {item.id for item in list_contributions(session, repo)} == {public.id}
    assert {item.id for item in list_contributions(session, repo, include_private=True)} == {
        private.id, public.id,
    }


def test_delete_contribution_records_revision_and_unlinks_documents_only_when_allowed(session, user):
    repo = make_repository(session, user, title="Contribution Deletion Repository",
                           visibility="Public", published=True)
    removable = _contribution(session, repo, user, title="Removable Record")
    kept = _contribution(session, repo, user, title="Linked Record")
    upload_document(session, repo, user, b"Linked evidence text.", filename="linked.txt",
                    mime_type="text/plain", contribution_id=kept.id)
    with pytest.raises(ValidationError):
        delete_contribution(session, kept, user)
    delete_contribution(session, removable, user)
    assert get_contribution(session, removable.id) is None
    descriptions = [item.change_description for item in list_revisions(session, repo.id)]
    assert any("Removable Record" in text for text in descriptions)


def test_contribution_permissions(session, user, other_user):
    repo = make_repository(session, user, title="Contribution Permission Repository",
                           visibility="Public", published=True)
    with pytest.raises(PermissionError):
        _contribution(session, repo, other_user, title="Unauthorised Record")
    contribution = _contribution(session, repo, user)
    with pytest.raises(PermissionError):
        update_contribution(session, contribution, other_user, changes={"title": "Hijacked"})
    with pytest.raises(PermissionError):
        delete_contribution(session, contribution, other_user)


def test_tags_are_case_insensitively_reused(session, user):
    first = make_repository(session, user, title="First Tag Repository", tags=["Stratigraphy"])
    second = make_repository(session, user, title="Second Tag Repository", tags=["stratigraphy"])
    assert {tag.id for tag in first.tags} == {tag.id for tag in second.tags}


def test_storage_rejects_unsupported_types_bad_signatures_and_traversal():
    with pytest.raises(ValidationError):
        save_file(b"payload", filename="malware.exe", repository_uuid="storage-test")
    with pytest.raises(ValidationError):
        save_file(b"not really a pdf", filename="fake.pdf", repository_uuid="storage-test")
    with pytest.raises(ValidationError):
        save_file(b"x" * 64, filename="too_large.txt", repository_uuid="storage-test", max_bytes=32)
    with pytest.raises(ValidationError):
        resolve_stored_path("../database/omnology.db")


def test_stored_file_round_trip_and_safe_display_name():
    stored = save_file(b"plain field notes\n", filename="../../Field Notes.txt",
                       mime_type="text/plain", repository_uuid="storage-round-trip")
    assert stored.original_name == "Field Notes.txt"
    assert stored.stored_name != stored.original_name
    assert stored.absolute_path.is_file()
    assert stored.sha256
    assert resolve_stored_path(stored.relative_path) == stored.absolute_path
    assert read_file_bytes(stored.relative_path) == b"plain field notes\n"


def test_notifications_are_per_user_and_mark_all_read(session, user, other_user):
    notify(session, user.id, title="Revision accepted", message="Your change was reviewed.")
    notify(session, user.id, title="New comment", message="A discussion received a reply.")
    notify(session, other_user.id, title="Other user only")
    notify(session, 999_999, title="Missing recipient is ignored")
    session.flush()
    assert unread_count(session, user.id) == 2
    assert unread_count(session, other_user.id) == 1
    assert len(list_notifications(session, user.id)) == 2
    mark_all_read(session, user.id)
    session.flush()
    assert unread_count(session, user.id) == 0
    assert unread_count(session, other_user.id) == 1


def test_backup_archive_contains_database_copy_and_manifest(session, user):
    make_repository(session, user, title="Backup Test Repository", tags=["backup"])
    session.commit()
    archive_path = create_backup()
    assert archive_path.is_file()
    with zipfile.ZipFile(archive_path) as archive:
        names = set(archive.namelist())
        assert "BACKUP_INFO.txt" in names
        if settings.is_postgres or settings.storage_backend != "local":
            assert "database/rows.jsonl" in names
            assert "database/manifest.json" in names
            assert "OMNILOGY production backup" in archive.read("BACKUP_INFO.txt").decode("utf-8")
        else:
            assert "database/omnology.db" in names
            assert "OMNILOGY local backup" in archive.read("BACKUP_INFO.txt").decode("utf-8")
