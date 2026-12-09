"""Provider-independent, retrieval-first research assistant.

The default implementation is entirely local and extractive. It retrieves
verbatim passages and selects relevant sentences. It does not generate novel
claims, citations or findings, and it clearly labels extracted text.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Protocol

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from core.utilities import owner_label_for_repository, truncate
from database.models import DocumentExtraction, Repository, ResearchDocument, User
from services.search_service import expand_terms, query_terms


@dataclass
class RetrievedPassage:
    repository_id: int
    repository_title: str
    author: str
    document_id: int
    filename: str
    text: str
    score: float


@dataclass
class AssistantResponse:
    query: str
    provider: str
    answer_kind: str
    extract: str
    passages: list[RetrievedPassage]
    notes: list[str] = field(default_factory=list)
    disclaimer: str = (
        "This local assistant retrieves and quotes indexed source text. It does not generate "
        "findings or invent citations. Verify every passage in its original document."
    )


class AnswerProvider(Protocol):
    name: str

    def compose(self, question: str, passages: list[RetrievedPassage]) -> tuple[str, str]:
        """Return (answer text, answer kind)."""


class LocalExtractiveProvider:
    """Deterministic sentence selection; no language model is loaded."""
    name = "Local extractive retrieval (no generative model)"

    def compose(self, question: str, passages: list[RetrievedPassage]) -> tuple[str, str]:
        if not passages:
            return "No indexed source passage matched this question. Try broader terms.", "no_result"
        terms = query_terms(question) + expand_terms(query_terms(question))
        selected: list[tuple[float, str, int]] = []
        for index, passage in enumerate(passages[:4], start=1):
            sentences = re.split(r"(?<=[.!?])\s+|\n{2,}", passage.text)
            scored: list[tuple[int, str]] = []
            for sentence in sentences:
                clean = re.sub(r"\s+", " ", sentence).strip()
                if len(clean) < 35:
                    continue
                score = sum(1 for term in terms if term in clean.lower())
                if score:
                    scored.append((score, clean))
            if not scored:
                continue
            scored.sort(key=lambda item: item[0], reverse=True)
            chosen = truncate(scored[0][1], 320)
            selected.append((scored[0][0], chosen, index))
        selected.sort(reverse=True)
        if not selected:
            # Show a verbatim opening passage rather than making up an answer.
            first = passages[0]
            opening = truncate(re.sub(r"\s+", " ", first.text).strip(), 380)
            return (f"Source [1] “{first.repository_title}” contains the following relevant text:\n\n"
                    f"“{opening}”"), "retrieved_passage"
        lines = []
        for _, sentence, citation in selected[:4]:
            lines.append(f"“{sentence}” [{citation}]")
        return ("Extractive answer assembled from verbatim source sentences:\n\n" + "\n\n".join(lines)), \
               "extractive_sentences"


PROVIDERS: dict[str, AnswerProvider] = {
    "local_extractive": LocalExtractiveProvider(),
}


def get_provider() -> AnswerProvider:
    requested = os.getenv("OMNILOGY_AI_PROVIDER", "local_extractive").strip().lower()
    if requested in PROVIDERS:
        return PROVIDERS[requested]
    return PROVIDERS["local_extractive"]


def _public_document_rows(session: Session, limit: int = 400):
    stmt = select(
        ResearchDocument.id,
        ResearchDocument.repository_id,
        ResearchDocument.original_filename,
        ResearchDocument.relative_path,
        DocumentExtraction.text,
        Repository.title,
        Repository.owner_id,
        Repository.id,
    ).join(Repository, Repository.id == ResearchDocument.repository_id).join(
        DocumentExtraction, DocumentExtraction.document_id == ResearchDocument.id
    ).where(
        ResearchDocument.is_current.is_(True),
        DocumentExtraction.status == "complete",
        DocumentExtraction.text != "",
        Repository.is_deleted.is_(False),
        Repository.visibility == "Public",
        Repository.publication_status == "Published",
    ).limit(limit)
    return session.execute(stmt).all()


def retrieve_passages(session: Session, question: str, *, top_k: int = 5, max_chars: int = 7000) -> list[RetrievedPassage]:
    question = (question or "").strip()[:300]
    if len(question) < 3:
        return []
    rows = _public_document_rows(session)
    if not rows:
        return []
    terms = query_terms(question)
    expanded = expand_terms(terms)
    repository_ids = {row.repository_id for row in rows}
    repos = {repo.id: repo for repo in session.scalars(select(Repository).options(
        selectinload(Repository.owner).selectinload(User.profile)
    ).where(Repository.id.in_(repository_ids))).all()}
    documents: list[tuple[object, str]] = []
    for row in rows:
        text = (row.text or "")[:max_chars]
        if not text.strip():
            continue
        # Prefix metadata to improve retrieval, but quote only document text.
        enriched = f"{row.title} {row.original_filename}\n{text}"
        documents.append((row, enriched))
    if not documents:
        return []
    try:
        vectoriser = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1,
                                     sublinear_tf=True, max_features=20_000)
        matrix = vectoriser.fit_transform([text for _, text in documents])
        query_vec = vectoriser.transform([" ".join(terms + expanded)])
        scores = cosine_similarity(query_vec, matrix).ravel()
    except ValueError:
        return []
    order = np.argsort(-scores)
    passages: list[RetrievedPassage] = []
    seen_repos: dict[int, int] = {}
    for idx in order:
        score = float(scores[int(idx)])
        row, text = documents[int(idx)]
        if score < 0.02:
            continue
        if seen_repos.get(row.repository_id, 0) >= 2:
            continue
        repo = repos.get(row.repository_id)
        if repo is None:
            continue
        passages.append(RetrievedPassage(
            repository_id=repo.id,
            repository_title=repo.title,
            author=owner_label_for_repository(repo),
            document_id=row.id,
            filename=row.original_filename,
            text=text,
            score=score,
        ))
        seen_repos[row.repository_id] = seen_repos.get(row.repository_id, 0) + 1
        if len(passages) >= top_k:
            break
    return passages


def answer_question(session: Session, question: str) -> AssistantResponse:
    question = (question or "").strip()[:500]
    provider = get_provider()
    passages = retrieve_passages(session, question)
    extract, kind = provider.compose(question, passages)
    notes = [
        "Retrieval runs entirely on this computer using TF-IDF over indexed public documents.",
        "The original document and repository are listed for every passage. No external AI service is called.",
    ]
    if not passages:
        notes.append("No matching indexed text was found. This is not a negative research finding.")
    return AssistantResponse(
        query=question,
        provider=provider.name,
        answer_kind=kind,
        extract=extract,
        passages=passages,
        notes=notes,
    )
