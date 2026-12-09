"""Document storage, extraction, search indexing and revision preservation."""
from __future__ import annotations

import pytest

from core.validation import ValidationError
from services.document_service import (
    document_text,
    list_documents,
    read_document,
    replace_document,
    retire_document,
    upload_document,
    verify_file_integrity,
)
from services.search_service import search_research
from support import make_repository

FIELD_NOTES = b"""Riverbend survey field notes.

The excavation exposed a dark clay layer over a sandy deposit. Pottery fragments
were recorded in context with stratigraphic coordinates and photographs.

This document is a test fixture and contains no real archaeological finding.
"""


def test_text_document_is_stored_extracted_and_searchable(session, user):
    repo = make_repository(session, user, title="Public Searchable Survey",
                           visibility="Public", published=True, tags=["stratigraphy"])
    document = upload_document(
        session, repo, user, FIELD_NOTES,
        filename="riverbend_notes.txt", mime_type="text/plain",
        description="Test field notes.",
    )
    assert document.is_current is True
    assert document.version_number == 1
    assert document.extraction is not None
    assert document.extraction.status == "complete"
    assert "dark clay layer" in document.extraction.text
    assert verify_file_integrity(document) is True
    assert read_document(document) == FIELD_NOTES
    hits, meta = search_research(session, "pottery stratigraphic")
    assert any(hit.repository.id == repo.id and hit.match_type == "Exact keyword match" for hit in hits)
    assert meta["total_candidates"] >= 1


def test_private_repository_documents_do_not_leak_into_search(session, user):
    repo = make_repository(session, user, title="Private Field Notes",
                           visibility="Private", published=False)
    upload_document(session, repo, user, FIELD_NOTES, filename="private_notes.txt",
                    mime_type="text/plain")
    hits, meta = search_research(session, "pottery stratigraphic excavation")
    assert hits == []
    assert meta["total_candidates"] == 0


def test_replace_retires_previous_file_and_creates_new_version(session, user):
    repo = make_repository(session, user, title="Replacement Test",
                           visibility="Public", published=True)
    original = upload_document(session, repo, user, FIELD_NOTES,
                               filename="notes.txt", mime_type="text/plain")
    replacement = replace_document(
        session, original, user, b"Replacement text describing a new excavation season.",
        filename="notes.txt", mime_type="text/plain", change_description="Corrected field notes",
    )
    assert original.is_current is False
    assert replacement.is_current is True
    assert replacement.version_number == 2
    assert "Replacement text" in document_text(replacement)
    documents = list_documents(session, repo.id, include_retired=True)
    assert {doc.id for doc in documents} == {original.id, replacement.id}
    current = list_documents(session, repo.id, include_retired=False)
    assert [doc.id for doc in current] == [replacement.id]
    with pytest.raises(ValidationError):
        replace_document(session, original, user, b"x", filename="notes.txt")


def test_retired_current_file_is_preserved_but_no_longer_current(session, user):
    repo = make_repository(session, user, title="Retirement Test",
                           visibility="Public", published=True)
    document = upload_document(session, repo, user, FIELD_NOTES,
                               filename="retire_me.txt", mime_type="text/plain")
    retire_document(session, document, user)
    assert document.is_current is False
    assert read_document(document) == FIELD_NOTES
    assert list_documents(session, repo.id, include_retired=False) == []
    assert [doc.id for doc in list_documents(session, repo.id, include_retired=True)] == [document.id]


def test_document_upload_requires_repository_edit_permission(session, user, other_user):
    repo = make_repository(session, user, title="Owner Controlled Files",
                           visibility="Public", published=True)
    with pytest.raises(PermissionError):
        upload_document(session, repo, other_user, FIELD_NOTES,
                        filename="intruder.txt", mime_type="text/plain")


def test_unsupported_file_type_is_rejected_and_no_record_created(session, user):
    repo = make_repository(session, user, title="File Validation Test",
                           visibility="Public", published=True)
    with pytest.raises((ValidationError, ValueError)):
        upload_document(session, repo, user, b"malicious", filename="payload.exe",
                        mime_type="application/octet-stream")
    assert list_documents(session, repo.id) == []
