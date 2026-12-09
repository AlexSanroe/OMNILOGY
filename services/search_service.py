"""CPU-friendly research discovery with explicit keyword vs similarity labels.

The corpus is generated from public, published repositories only. TF-IDF and
cosine similarity provide transparent lexical similarity; they are not
semantic understanding. Curated related-term expansion is applied only to the
similarity query and is disclosed in the UI.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from config.constants import DOMAINS
from database.models import DocumentExtraction, Repository, ResearchDocument, User
from core.utilities import owner_label_for_repository, truncate

MAX_REPOS = 600
MAX_DOCS = 1200
MAX_DOC_CHARS = 15_000
MAX_QUERY = 300
STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "were", "was", "are", "has", "have",
    "into", "their", "there", "also", "which", "about", "during", "these", "those", "research",
    "study", "find", "findings", "what", "where", "when", "who", "why", "how", "does", "did",
    "can", "could", "should", "would", "researching", "documented", "document",
}

# Small, explicit, inspectable expansions. They compensate for vocabulary
# variation, not meaning. Every expansion is shown with similarity results.
RELATED_TERMS: dict[str, tuple[str, ...]] = {
    "tamil": ("tamilakam", "sangam", "chola", "pandya", "chera"),
    "sangam": ("tamil", "tamilakam", "ancient tamil"),
    "tamilakam": ("tamil", "sangam", "ancient tamil"),
    "fossil": ("palaeontology", "paleontology", "palaeontological", "paleontological", "taphonomy"),
    "paleontology": ("palaeontology", "fossil", "palaeobiology", "prehistoric life"),
    "palaeontology": ("paleontology", "fossil", "palaeobiology", "prehistoric life"),
    "plant": ("flora", "botanical", "herbarium", "vegetation", "botany"),
    "botany": ("plant", "flora", "herbarium", "vegetation", "ethnobotany"),
    "animal": ("fauna", "wildlife", "zoology", "species", "mammal", "bird"),
    "zoology": ("animal", "fauna", "wildlife", "mammal", "ornithology"),
    "climate": ("palaeoclimate", "paleoclimate", "environmental change", "drought", "monsoon"),
    "civilization": ("civilisation", "urbanism", "ancient state", "kingdom", "empire"),
    "civilisation": ("civilization", "urbanism", "ancient state", "kingdom", "empire"),
    "mountain": ("highland", "alpine", "himalaya", "himalayan", "montane"),
    "museum": ("collection", "curation", "heritage", "provenance", "accession"),
    "artifact": ("artefact", "material culture", "sherd", "pottery", "inscription"),
    "artefact": ("artifact", "material culture", "sherd", "pottery", "inscription"),
    "architecture": ("monument", "temple", "building", "masonry", "vernacular"),
}

TERM_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9\-']+")


@dataclass
class RepositoryCorpusItem:
    repository: Repository
    searchable_text: str
    source_text: str
    document_labels: list[str] = field(default_factory=list)


@dataclass
class SearchHit:
    repository: Repository
    score: float
    match_type: str
    matched_terms: list[str]
    excerpt: str
    expanded_terms: list[str] = field(default_factory=list)


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower())


def query_terms(query: str) -> list[str]:
    seen: set[str] = set()
    terms: list[str] = []
    for match in TERM_RE.findall(_normalise(query)[:MAX_QUERY]):
        if len(match) < 3 or match in STOPWORDS or match in seen:
            continue
        seen.add(match)
        terms.append(match)
    return terms[:12]


def expand_terms(terms: Iterable[str]) -> list[str]:
    expanded: list[str] = []
    for term in terms:
        for related in RELATED_TERMS.get(term, ()):
            if related not in expanded:
                expanded.append(related)
    return expanded[:10]


def _metadata_text(repo: Repository) -> str:
    owner = repo.owner
    profile = owner.profile if owner else None
    author = profile.full_name if profile and profile.full_name else (owner.username if owner else "")
    org = repo.organization.name if repo.organization else ""
    tags = " ".join(tag.name for tag in repo.tags)
    return " ".join(filter(None, [
        repo.title, repo.description, repo.domain, repo.subcategory, repo.location_name,
        author, owner.username if owner else "", org, tags, repo.license,
    ]))


def build_public_corpus(
    session: Session,
    *,
    domain: str | None = None,
    tag: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = MAX_REPOS,
) -> list[RepositoryCorpusItem]:
    stmt = select(Repository).where(
        Repository.is_deleted.is_(False),
        Repository.visibility == "Public",
        Repository.publication_status == "Published",
    ).options(
        selectinload(Repository.tags),
        selectinload(Repository.owner).selectinload(User.profile),
        selectinload(Repository.organization),
    )
    if domain:
        stmt = stmt.where(Repository.domain == domain)
    if date_from:
        stmt = stmt.where(Repository.published_at >= date_from)
    if date_to:
        stmt = stmt.where(Repository.published_at <= date_to)
    stmt = stmt.order_by(Repository.published_at.desc()).limit(limit)
    repos = list(session.scalars(stmt).all())
    if tag:
        target = tag.casefold()
        repos = [r for r in repos if any(t.name.casefold() == target for t in r.tags)]
    if not repos:
        return []
    repo_by_id = {repo.id: repo for repo in repos}
    doc_stmt = select(
        ResearchDocument.repository_id,
        ResearchDocument.original_filename,
        DocumentExtraction.text,
    ).join(DocumentExtraction, DocumentExtraction.document_id == ResearchDocument.id).where(
        ResearchDocument.is_current.is_(True),
        ResearchDocument.repository_id.in_(list(repo_by_id.keys())),
    ).order_by(ResearchDocument.created_at.desc()).limit(MAX_DOCS)
    docs_by_repo: dict[int, list[tuple[str, str]]] = {}
    for repo_id, filename, text in session.execute(doc_stmt).all():
        if repo_id in docs_by_repo and len(docs_by_repo[repo_id]) >= 2:
            continue
        if text:
            docs_by_repo.setdefault(repo_id, []).append((filename, text[:MAX_DOC_CHARS]))
    items: list[RepositoryCorpusItem] = []
    for repo in repos:
        docs = docs_by_repo.get(repo.id, [])
        source_text = "\n\n".join(text for _, text in docs)
        searchable = _term_text(_metadata_text(repo) + "\n" + source_text)
        items.append(RepositoryCorpusItem(
            repository=repo,
            searchable_text=searchable,
            source_text=source_text,
            document_labels=[filename for filename, _ in docs],
        ))
    return items


def _term_text(text: str) -> str:
    return _normalise(text)


def _sentence_excerpt(source: str, terms: list[str], max_chars: int = 420) -> str:
    if not source.strip():
        return ""
    sentences = re.split(r"(?<=[.!?])\s+|\n{2,}", source)
    scored: list[tuple[int, str]] = []
    for sentence in sentences[:600]:
        clean = re.sub(r"\s+", " ", sentence).strip()
        if len(clean) < 25:
            continue
        lower = clean.lower()
        score = sum(1 for term in terms if term in lower)
        if score:
            scored.append((score, clean))
    if scored:
        scored.sort(key=lambda pair: (pair[0], min(len(pair[1]), 400)), reverse=True)
        return truncate(scored[0][1], max_chars)
    return truncate(re.sub(r"\s+", " ", source), max_chars)


def search_research(
    session: Session,
    query: str,
    *,
    domain: str | None = None,
    author: str = "",
    tag: str = "",
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = 24,
) -> tuple[list[SearchHit], dict]:
    """Search public research, returning explicit keyword and similarity hits."""
    query = (query or "").strip()[:MAX_QUERY]
    items = build_public_corpus(session, domain=domain, tag=tag, date_from=date_from, date_to=date_to)
    if author.strip():
        needle = author.strip().casefold()
        items = [item for item in items if needle in (
            owner_label_for_repository(item.repository) + " " +
            (item.repository.owner.username if item.repository.owner else "")
        ).casefold()]
    if not items:
        return [], {"query_terms": [], "expanded_terms": [], "total_candidates": 0, "method": "tf-idf"}
    if not query:
        hits = [
            SearchHit(item.repository, 0.0, "Recently published", [], _sentence_excerpt(item.source_text or item.repository.description, []))
            for item in items[:limit]
        ]
        return hits, {"query_terms": [], "expanded_terms": [], "total_candidates": len(items),
                      "method": "recent public research"}
    terms = query_terms(query)
    if not terms:
        return [], {"query_terms": [], "expanded_terms": [], "total_candidates": len(items),
                    "method": "keyword + tf-idf"}
    expanded = expand_terms(terms)
    phrase = _normalise(query)
    exact_ids: set[int] = set()
    matched_by_repo: dict[int, list[str]] = {}
    for item in items:
        hits = [term for term in terms if term in item.searchable_text]
        if phrase.startswith(" ") is False and len(phrase) > 4 and phrase in item.searchable_text:
            hits = terms[:] # full phrase is a strong keyword match
        if hits:
            exact_ids.add(item.repository.id)
            matched_by_repo[item.repository.id] = hits
    corpora = [item.searchable_text for item in items]
    similarity = np.zeros(len(items))
    expanded_query = " ".join(terms + expanded)
    try:
        vectoriser = TfidfVectorizer(
            stop_words="english", ngram_range=(1, 2), min_df=1,
            sublinear_tf=True, max_features=20_000,
        )
        matrix = vectoriser.fit_transform(corpora)
        qvec = vectoriser.transform([expanded_query])
        similarity = cosine_similarity(qvec, matrix).ravel()
    except ValueError:
        # Empty vocabulary (e.g. all terms stop words): keyword hits can still be returned.
        pass
    ranked_indices = np.argsort(-similarity)[: max(limit * 3, 20)]
    hits: list[SearchHit] = []
    seen: set[int] = set()
    for idx in ranked_indices:
        item = items[int(idx)]
        repo_id = item.repository.id
        if repo_id in seen:
            continue
        score = float(similarity[int(idx)])
        exact = repo_id in exact_ids
        if not exact and score < 0.035:
            continue
        excerpt = _sentence_excerpt(item.source_text, terms + expanded)
        if not excerpt:
            excerpt = truncate(item.repository.description, 400)
        hits.append(SearchHit(
            repository=item.repository,
            score=score if not exact else max(score, 0.62),
            match_type="Exact keyword match" if exact else "Similarity-based suggestion",
            matched_terms=matched_by_repo.get(repo_id, []) if exact else expanded[:5],
            excerpt=excerpt,
            expanded_terms=expanded if not exact else [],
        ))
        seen.add(repo_id)
    # Exact matches first, then by score.
    hits.sort(key=lambda h: (h.match_type != "Exact keyword match", -h.score))
    meta = {
        "query_terms": terms,
        "expanded_terms": expanded,
        "total_candidates": len(items),
        "method": "keyword matching + TF-IDF cosine similarity",
        "disclaimer": (
            "Exact keyword matches are literal term matches. Similarity-based suggestions are "
            "lexical similarity scores and do not establish semantic or scientific equivalence."
        ),
    }
    return hits[:limit], meta


def similar_research(
    session: Session,
    repository: Repository,
    *,
    limit: int = 6,
) -> list[SearchHit]:
    if repository.visibility != "Public" or repository.publication_status != "Published":
        return []
    items = build_public_corpus(session, limit=MAX_REPOS)
    target_index = next((i for i, item in enumerate(items) if item.repository.id == repository.id), None)
    if target_index is None:
        items.insert(0, RepositoryCorpusItem(
            repository=repository,
            searchable_text=_normalise(_metadata_text(repository) + "\n" + " ".join(
                (doc.extraction.text[:MAX_DOC_CHARS] if doc.extraction else "")
                for doc in repository.documents if doc.is_current and doc.extraction
            )),
            source_text="",
        ))
        target_index = 0
    if len(items) < 2:
        return []
    try:
        vectoriser = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1,
                                     sublinear_tf=True, max_features=20_000)
        matrix = vectoriser.fit_transform([item.searchable_text for item in items])
    except ValueError:
        return []
    scores = cosine_similarity(matrix[target_index], matrix).ravel()
    order = np.argsort(-scores)
    results: list[SearchHit] = []
    base_terms = query_terms(repository.title + " " + repository.description)[:8]
    for idx in order:
        item = items[int(idx)]
        if item.repository.id == repository.id or scores[int(idx)] < 0.03:
            continue
        results.append(SearchHit(
            repository=item.repository,
            score=float(scores[int(idx)]),
            match_type="Lexical similarity",
            matched_terms=base_terms,
            excerpt=_sentence_excerpt(item.source_text, base_terms) or truncate(item.repository.description, 400),
        ))
        if len(results) >= limit:
            break
    return results


def available_filter_values(session: Session) -> dict[str, list[str]]:
    domains = list(session.scalars(select(Repository.domain).where(
        Repository.visibility == "Public", Repository.publication_status == "Published",
        Repository.is_deleted.is_(False),
    ).distinct().order_by(Repository.domain)).all())
    return {"domains": [d for d in domains if d in DOMAINS]}
