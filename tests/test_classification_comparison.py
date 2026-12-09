"""Explainable classification and lexical comparison tests."""
from __future__ import annotations

import pytest

from services.classification_service import classify_repository, classify_text
from services.comparison_service import compare_records
from services.document_service import upload_document
from support import make_repository


def test_domain_classification_uses_transparent_keyword_evidence():
    result = classify_text(
        "Excavation of a settlement mound recorded pottery, stratigraphy and context sheets "
        "from an archaeological survey."
    )
    assert result.suggested_domain == "Archaeology"
    assert result.confidence > 0
    assert result.supporting_terms
    assert "not" in result.note.lower() or "heuristic" in result.note.lower()


def test_classification_returns_no_confident_domain_for_unrelated_text():
    result = classify_text("a b c d e f g h i j k l m n o p")
    assert result.suggested_domain is None
    assert result.confidence == 0.0


def test_repository_classification_incorporates_documents(session, user):
    repo = make_repository(session, user, title="General Field Record",
                           visibility="Public", published=True, domain="Zoology")
    upload_document(
        session, repo, user,
        b"Camera trap observation of a nocturnal mammal in forest habitat. Species identification "
        b"and behaviour notes were recorded.",
        filename="camera_trap.txt", mime_type="text/plain",
    )
    result = classify_repository(session, repo)
    assert result.suggested_domain in {"Zoology", "Botany", "Geology", "Anthropology"}
    assert result.supporting_terms


def test_comparison_reports_lexical_similarity_not_equivalence(session, user):
    first = make_repository(session, user, title="Coastal Stratigraphy Record A",
                            visibility="Public", published=True, domain="Geology")
    second = make_repository(session, user, title="Coastal Stratigraphy Record B",
                             visibility="Public", published=True, domain="Geology")
    upload_document(session, first, user,
                    b"The coastal outcrop contains sandstone and mudstone units with bedding planes.",
                    filename="outcrop_a.txt", mime_type="text/plain")
    upload_document(session, second, user,
                    b"The coastal outcrop contains sandstone and mudstone layers with bedding planes.",
                    filename="outcrop_b.txt", mime_type="text/plain")
    result = compare_records(session, [first.id, second.id])
    assert len(result.records) == 2
    assert len(result.pairwise) == 1
    assert 0.0 <= result.pairwise[0]["similarity"] <= 1.0
    assert "not proof" in result.disclaimer.lower()
    assert result.shared_keywords


def test_comparison_rejects_fewer_than_two_or_more_than_five_records(session, user):
    repo = make_repository(session, user, title="Single Record", visibility="Public", published=True)
    with pytest.raises(ValueError):
        compare_records(session, [repo.id])
    repos = [
        make_repository(session, user, title=f"Comparison Record {index}",
                        visibility="Public", published=True)
        for index in range(6)
    ]
    with pytest.raises(ValueError):
        compare_records(session, [item.id for item in repos])


def test_comparison_enforces_private_record_access(session, user, other_user):
    public = make_repository(session, user, title="Public Comparison Record",
                             visibility="Public", published=True)
    private = make_repository(session, user, title="Private Comparison Record",
                              visibility="Private", published=False)
    with pytest.raises(PermissionError):
        compare_records(session, [public.id, private.id], other_user)
    result = compare_records(session, [public.id, private.id], user)
    assert len(result.records) == 2
