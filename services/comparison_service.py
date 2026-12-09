"""Transparent text comparison across research records."""
from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import combinations

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.permissions import can_view_repository
from core.utilities import format_date, owner_label_for_repository, truncate
from database.models import ResearchContribution, ResearchDocument, Repository
from services.classification_service import extract_keywords

MAX_TEXTS = 12
MAX_SENTENCES = 160
MAX_SOURCE_CHARS = 30_000


@dataclass
class ComparedRecord:
    repository: Repository
    title: str
    author: str
    domain: str
    tags: list[str]
    updated: str
    corpus_text: str
    source_filename: str
    keywords: list[str]


@dataclass
class PassageMatch:
    left_title: str
    right_title: str
    left_passage: str
    right_passage: str
    similarity: float


@dataclass
class ComparisonResult:
    records: list[ComparedRecord]
    pairwise: list[dict]
    shared_keywords: list[str]
    overlapping_passages: list[PassageMatch]
    disclaimer: str = (
        "Cosine similarity measures shared vocabulary in the selected texts. It is not proof that "
        "findings, interpretations or claims are scientifically equivalent. Always inspect the sources."
    )


def _record_corpus(session: Session, repository: Repository) -> tuple[str, str, list[str], list[str]]:
    parts = [repository.title, repository.description, repository.domain, repository.subcategory,
             " ".join(tag.name for tag in repository.tags)]
    keywords = extract_keywords("\n".join(parts), 18)
    doc_names: list[str] = []
    contributions = session.scalars(select(ResearchContribution).where(
        ResearchContribution.repository_id == repository.id).limit(10)).all()
    for contribution in contributions:
        parts.extend([contribution.title, contribution.description, contribution.sources,
                      contribution.provenance])
    docs = session.scalars(select(ResearchDocument).where(
        ResearchDocument.repository_id == repository.id,
        ResearchDocument.is_current.is_(True),
    ).limit(6)).all()
    for doc in docs:
        if doc.extraction and doc.extraction.text:
            parts.append(doc.extraction.text[:MAX_SOURCE_CHARS])
            doc_names.append(doc.original_filename)
    return "\n\n".join(parts), ", ".join(doc_names) or "Metadata only", keywords, doc_names


def _sentences(text: str, title: str, filename: str) -> list[tuple[str, str, str]]:
    results: list[tuple[str, str, str]] = []
    for paragraph in re.split(r"\n{2,}", text):
        for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
            clean = re.sub(r"\s+", " ", sentence).strip()
            if 50 <= len(clean) <= 700:
                results.append((title, filename, clean))
            if len(results) >= MAX_SENTENCES:
                return results
    return results


def compare_records(session: Session, repository_ids: list[int], user=None) -> ComparisonResult:
    unique_ids = list(dict.fromkeys(repository_ids))
    if len(unique_ids) < 2:
        raise ValueError("Select at least two research records to compare.")
    if len(unique_ids) > 5:
        raise ValueError("Compare at most five research records at a time.")
    repositories = list(session.scalars(select(Repository).where(
        Repository.id.in_(unique_ids), Repository.is_deleted.is_(False))).all())
    by_id = {repo.id: repo for repo in repositories}
    ordered = [by_id[item_id] for item_id in unique_ids if item_id in by_id]
    if len(ordered) < 2:
        raise ValueError("Two accessible research records are required.")
    for repository in ordered:
        if not can_view_repository(session, user, repository):
            raise PermissionError("You do not have access to one or more selected research records.")
    records: list[ComparedRecord] = []
    texts: list[str] = []
    for repository in ordered:
        corpus, filename, keywords, _ = _record_corpus(session, repository)
        text = corpus[:MAX_SOURCE_CHARS]
        texts.append(text or repository.title)
        records.append(ComparedRecord(
            repository=repository,
            title=repository.title,
            author=owner_label_for_repository(repository),
            domain=repository.domain,
            tags=sorted(tag.name for tag in repository.tags),
            updated=format_date(repository.updated_at),
            corpus_text=text,
            source_filename=filename,
            keywords=keywords,
        ))
    matrix = None
    try:
        vectoriser = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1,
                                     sublinear_tf=True, max_features=25_000)
        matrix = vectoriser.fit_transform(texts)
        similarities = cosine_similarity(matrix)
    except ValueError:
        similarities = np.zeros((len(texts), len(texts)))
    pairwise: list[dict] = []
    shared: set[str] = set()
    for i, j in combinations(range(len(records)), 2):
        keyword_overlap = sorted(set(records[i].keywords) & set(records[j].keywords))
        shared.update(keyword_overlap)
        pairwise.append({
            "left": records[i].title,
            "right": records[j].title,
            "similarity": float(similarities[i, j]) if similarities is not None else 0.0,
            "shared_keywords": keyword_overlap[:12],
        })
    # Passage overlap uses sentence pair cosine similarity, not sentence identity.
    sentence_rows: list[tuple[str, str, str]] = []
    for record in records:
        sentence_rows.extend(_sentences(record.corpus_text, record.title, record.source_filename))
    sentence_rows = sentence_rows[:MAX_SENTENCES]
    passage_matches: list[PassageMatch] = []
    if len(sentence_rows) >= 2:
        try:
            sent_vectoriser = TfidfVectorizer(stop_words="english", ngram_range=(1, 1),
                                              min_df=1, sublinear_tf=True, max_features=10_000)
            sent_matrix = sent_vectoriser.fit_transform([row[2] for row in sentence_rows])
            sent_scores = cosine_similarity(sent_matrix)
            candidates: list[tuple[float, int, int]] = []
            for a, b in combinations(range(len(sentence_rows)), 2):
                if sentence_rows[a][0] == sentence_rows[b][0]:
                    continue
                score = float(sent_scores[a, b])
                if score >= 0.25:
                    candidates.append((score, a, b))
            candidates.sort(reverse=True)
            selected: set[tuple[str, str]] = set()
            for score, a, b in candidates[:30]:
                key = tuple(sorted((sentence_rows[a][0], sentence_rows[b][0])))
                if key in selected:
                    continue
                selected.add(key)
                passage_matches.append(PassageMatch(
                    left_title=sentence_rows[a][0],
                    right_title=sentence_rows[b][0],
                    left_passage=truncate(sentence_rows[a][2], 380),
                    right_passage=truncate(sentence_rows[b][2], 380),
                    similarity=score,
                ))
                if len(passage_matches) >= 6:
                    break
        except ValueError:
            pass
    return ComparisonResult(
        records=records,
        pairwise=pairwise,
        shared_keywords=sorted(shared, key=lambda word: (-len(word), word))[:24],
        overlapping_passages=passage_matches,
    )
