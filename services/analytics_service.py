"""Real analytics derived only from database records.

Public statistics exclude private/draft repositories. Demonstration records are
counted separately so they can never be mistaken for genuine submissions.
"""
from __future__ import annotations

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database.models import (
    DocumentExtraction,
    MuseumObject,
    Organization,
    Repository,
    RepositoryTag,
    ResearchContribution,
    ResearchDocument,
    Revision,
    Tag,
    User,
)


def _public_repo_ids():
    return select(Repository.id).where(
        Repository.is_deleted.is_(False),
        Repository.visibility == "Public",
        Repository.publication_status == "Published",
    )


def public_stats(session: Session) -> dict:
    repo_ids = _public_repo_ids()
    repos = int(session.scalar(select(func.count()).select_from(Repository).where(
        Repository.is_deleted.is_(False), Repository.visibility == "Public",
        Repository.publication_status == "Published")) or 0)
    demo_repos = int(session.scalar(select(func.count()).select_from(Repository).where(
        Repository.is_deleted.is_(False), Repository.visibility == "Public",
        Repository.publication_status == "Published", Repository.is_demo.is_(True))) or 0)
    contributions = int(session.scalar(select(func.count()).select_from(ResearchContribution).where(
        ResearchContribution.repository_id.in_(repo_ids),
        ResearchContribution.visibility == "Public")) or 0)
    documents = int(session.scalar(select(func.count()).select_from(ResearchDocument).where(
        ResearchDocument.repository_id.in_(repo_ids),
        ResearchDocument.is_current.is_(True))) or 0)
    extracted = int(session.scalar(select(func.count()).select_from(DocumentExtraction).where(
        DocumentExtraction.document_id.in_(select(ResearchDocument.id).where(
            ResearchDocument.repository_id.in_(repo_ids), ResearchDocument.is_current.is_(True))),
        DocumentExtraction.status == "complete")) or 0)
    researchers = int(session.scalar(select(func.count()).select_from(User).where(
        User.is_active.is_(True))) or 0)
    orgs = int(session.scalar(select(func.count()).select_from(Organization)) or 0)
    museum_objects = int(session.scalar(select(func.count()).select_from(MuseumObject)) or 0)
    tags = int(session.scalar(select(func.count(func.distinct(RepositoryTag.tag_id))).where(
        RepositoryTag.repository_id.in_(repo_ids))) or 0)
    return {
        "repositories": repos,
        "demo_repositories": demo_repos,
        "real_repositories": repos - demo_repos,
        "contributions": contributions,
        "documents": documents,
        "extracted_documents": extracted,
        "researchers": researchers,
        "organizations": orgs,
        "museum_objects": museum_objects,
        "topics": tags,
    }


def domain_distribution(session: Session, include_demo: bool = True) -> pd.DataFrame:
    stmt = select(Repository.domain, Repository.is_demo, func.count(Repository.id)).where(
        Repository.is_deleted.is_(False),
        Repository.visibility == "Public",
        Repository.publication_status == "Published",
    ).group_by(Repository.domain, Repository.is_demo).order_by(func.count(Repository.id).desc())
    rows = session.execute(stmt).all()
    if not rows:
        return pd.DataFrame(columns=["domain", "records", "demo_records"])
    data = [{"domain": d, "is_demo": bool(demo), "count": int(count)} for d, demo, count in rows]
    df = pd.DataFrame(data)
    pivot = df.pivot_table(index="domain", columns="is_demo", values="count", aggfunc="sum", fill_value=0)
    if True not in pivot.columns:
        pivot[True] = 0
    if False not in pivot.columns:
        pivot[False] = 0
    result = pd.DataFrame({
        "domain": pivot.index,
        "real_records": pivot[False].astype(int).values,
        "demo_records": pivot[True].astype(int).values,
    })
    result["records"] = result["real_records"] + result["demo_records"]
    if not include_demo:
        result = result[result["real_records"] > 0].copy()
        result["records"] = result["real_records"]
    return result.sort_values("records", ascending=False).reset_index(drop=True)


def publication_trends(session: Session, include_demo: bool = True) -> pd.DataFrame:
    stmt = select(
        func.strftime("%Y-%m", Repository.published_at).label("month"),
        Repository.is_demo,
        func.count(Repository.id),
    ).where(
        Repository.is_deleted.is_(False),
        Repository.visibility == "Public",
        Repository.publication_status == "Published",
        Repository.published_at.is_not(None),
    ).group_by("month", Repository.is_demo).order_by("month")
    rows = session.execute(stmt).all()
    if not rows:
        return pd.DataFrame(columns=["month", "real_records", "demo_records", "records"])
    records = []
    for month, demo, count in rows:
        records.append({"month": month or "Unknown", "kind": "Demonstration" if demo else "Real",
                        "count": int(count)})
    df = pd.DataFrame(records)
    pivot = df.pivot_table(index="month", columns="kind", values="count", aggfunc="sum", fill_value=0)
    for column in ("Real", "Demonstration"):
        if column not in pivot:
            pivot[column] = 0
    out = pd.DataFrame({
        "month": pivot.index,
        "real_records": pivot["Real"].astype(int).values,
        "demo_records": pivot["Demonstration"].astype(int).values,
    })
    out["records"] = out["real_records"] + out["demo_records"]
    if not include_demo:
        out = out[out["real_records"] > 0].copy()
        out["records"] = out["real_records"]
    return out.reset_index(drop=True)


def popular_topics(session: Session, include_demo: bool = True, limit: int = 12) -> pd.DataFrame:
    stmt = select(Tag.name, Repository.is_demo, func.count(RepositoryTag.repository_id)).join(
        RepositoryTag, RepositoryTag.tag_id == Tag.id
    ).join(Repository, Repository.id == RepositoryTag.repository_id).where(
        Repository.is_deleted.is_(False),
        Repository.visibility == "Public",
        Repository.publication_status == "Published",
    ).group_by(Tag.name, Repository.is_demo).order_by(func.count(RepositoryTag.repository_id).desc()).limit(limit * 3)
    rows = session.execute(stmt).all()
    data = []
    combined: dict[str, dict] = {}
    for tag, demo, count in rows:
        entry = combined.setdefault(tag, {"tag": tag, "real": 0, "demo": 0})
        if demo:
            entry["demo"] += int(count)
        else:
            entry["real"] += int(count)
    for entry in combined.values():
        data.append({"tag": entry["tag"], "real_uses": entry["real"], "demo_uses": entry["demo"],
                     "uses": entry["real"] + (entry["demo"] if include_demo else 0)})
    df = pd.DataFrame(data)
    if df.empty:
        return pd.DataFrame(columns=["tag", "uses", "real_uses", "demo_uses"])
    return df.sort_values("uses", ascending=False).head(limit).reset_index(drop=True)


def contributor_activity(session: Session, include_demo: bool = False, limit: int = 10) -> pd.DataFrame:
    repo_counts = select(Repository.owner_id, func.count(Repository.id).label("repos")).where(
        Repository.is_deleted.is_(False), Repository.visibility == "Public",
        Repository.publication_status == "Published",
    )
    if not include_demo:
        repo_counts = repo_counts.where(Repository.is_demo.is_(False))
    repo_counts = repo_counts.group_by(Repository.owner_id).subquery()
    contrib_counts = select(ResearchContribution.contributor_id, func.count(ResearchContribution.id).label("contribs")).join(
        Repository, Repository.id == ResearchContribution.repository_id).where(
        Repository.is_deleted.is_(False), Repository.visibility == "Public",
        Repository.publication_status == "Published",
    )
    if not include_demo:
        contrib_counts = contrib_counts.where(ResearchContribution.is_demo.is_(False))
    contrib_counts = contrib_counts.group_by(ResearchContribution.contributor_id).subquery()
    stmt = select(
        User.username, User.role,
        func.coalesce(repo_counts.c.repos, 0),
        func.coalesce(contrib_counts.c.contribs, 0),
    ).outerjoin(repo_counts, repo_counts.c.owner_id == User.id).outerjoin(
        contrib_counts, contrib_counts.c.contributor_id == User.id).where(
        (func.coalesce(repo_counts.c.repos, 0) + func.coalesce(contrib_counts.c.contribs, 0)) > 0
    ).order_by((func.coalesce(repo_counts.c.repos, 0) + func.coalesce(contrib_counts.c.contribs, 0)).desc()).limit(limit)
    rows = session.execute(stmt).all()
    return pd.DataFrame([
        {"researcher": username, "role": role, "repositories": int(repos), "contributions": int(contribs),
         "total": int(repos) + int(contribs)}
        for username, role, repos, contribs in rows
    ])


def collection_growth(session: Session) -> pd.DataFrame:
    stmt = select(
        func.strftime("%Y-%m", Repository.created_at).label("month"),
        func.count(Repository.id),
    ).where(
        Repository.is_deleted.is_(False), Repository.visibility == "Public",
        Repository.publication_status == "Published",
    ).group_by("month").order_by("month")
    rows = session.execute(stmt).all()
    if not rows:
        return pd.DataFrame(columns=["month", "new_records", "cumulative"])
    df = pd.DataFrame([{"month": month or "Unknown", "new_records": int(count)} for month, count in rows])
    df["cumulative"] = df["new_records"].cumsum()
    return df


def geographic_records(session: Session) -> pd.DataFrame:
    stmt = select(Repository.title, Repository.domain, Repository.latitude, Repository.longitude,
                  Repository.is_demo).where(
        Repository.is_deleted.is_(False), Repository.visibility == "Public",
        Repository.publication_status == "Published",
        Repository.latitude.is_not(None), Repository.longitude.is_not(None),
    ).limit(1000)
    rows = session.execute(stmt).all()
    return pd.DataFrame([{
        "title": title, "domain": domain, "lat": lat, "lon": lon,
        "kind": "Demonstration" if demo else "Real",
    } for title, domain, lat, lon, demo in rows])


def revision_activity(session: Session, limit: int = 10) -> pd.DataFrame:
    rows = session.execute(select(
        Repository.title, Repository.is_demo, func.count(Revision.id)
    ).join(Revision, Revision.repository_id == Repository.id).where(
        Repository.is_deleted.is_(False), Repository.visibility == "Public",
        Repository.publication_status == "Published",
    ).group_by(Repository.id).order_by(func.count(Revision.id).desc()).limit(limit)).all()
    return pd.DataFrame([{"repository": title, "demo": bool(demo), "revisions": int(count)}
                         for title, demo, count in rows])


def platform_health(session: Session) -> dict:
    docs_missing_extraction = int(session.scalar(select(func.count()).select_from(ResearchDocument).outerjoin(
        DocumentExtraction, DocumentExtraction.document_id == ResearchDocument.id
    ).where(ResearchDocument.is_current.is_(True), DocumentExtraction.id.is_(None))) or 0)
    failed_extractions = int(session.scalar(select(func.count()).select_from(DocumentExtraction).where(
        DocumentExtraction.status == "failed")) or 0)
    return {
        "documents_missing_extraction": docs_missing_extraction,
        "failed_extractions": failed_extractions,
    }
