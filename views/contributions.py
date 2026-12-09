"""Public contribution records and structured evidence submission."""
from __future__ import annotations

import streamlit as st
from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from components.cards import badge, empty_state, esc, page_header, section_title
from components.sidebar import navigate
from config.constants import (
    CONTRIBUTION_TYPES,
    DOMAINS,
    LICENSES,
)
from core.utilities import format_date, truncate
from database.connection import SessionLocal, session_scope
from database.models import Repository, ResearchContribution, User
from services.contribution_service import create_contribution, get_contribution
from services.repository_service import get_repository, user_repositories


def render(user) -> None:
    value = st.query_params.get("contribution")
    if isinstance(value, list):
        value = value[0] if value else None
    try:
        contribution_id = int(value) if value else None
    except (TypeError, ValueError):
        contribution_id = None
    if contribution_id:
        _detail(user, contribution_id)
    else:
        _list(user)


def _list(user) -> None:
    page_header(
        "Contributions",
        "Structured evidence records",
        "Contributions are individual research records: observations, measurements, documents, "
        "finds or interpretations. Review status is shown on every record. Unverified records are "
        "user submissions, not established facts.",
    )
    c1, c2 = st.columns([2.2, 1.2])
    with c1:
        search = st.text_input("Search contribution titles", key="contrib_search",
                               placeholder="Title keyword")
    with c2:
        domain = st.selectbox("Domain", ["All domains"] + DOMAINS, key="contrib_domain_filter")
    stmt = select(ResearchContribution).join(
        Repository, Repository.id == ResearchContribution.repository_id
    ).where(
        ResearchContribution.visibility == "Public",
        Repository.visibility == "Public",
        Repository.publication_status == "Published",
        Repository.is_deleted.is_(False),
    ).options(
        selectinload(ResearchContribution.tags),
        selectinload(ResearchContribution.contributor).selectinload(User.profile),
        selectinload(ResearchContribution.repository),
    ).order_by(ResearchContribution.created_at.desc()).limit(200)
    if search.strip():
        stmt = stmt.where(or_(
            ResearchContribution.title.ilike(f"%{search.strip()[:100]}%"),
            ResearchContribution.description.ilike(f"%{search.strip()[:100]}%"),
        ))
    if domain != "All domains":
        stmt = stmt.where(ResearchContribution.category.ilike(f"%{domain}%"))
    with SessionLocal() as session:
        records = list(session.scalars(stmt).all())
    st.caption(f"{len(records):,} public contribution records")
    if records:
        for record in records:
            st.markdown(
                f"""
                <div class="omni-card">
                  <div>{badge(record.contribution_type, "accent")}
                  {badge(record.review_status, "success" if record.review_status in {"Editor Verified", "Community Reviewed"} else "warning")}
                  {badge("DEMO", "demo") if record.is_demo else ""}</div>
                  <a href="?page=contribution&contribution={record.id}" style="color:inherit;text-decoration:none">
                    <div class="omni-card-title">{esc(record.title)}</div>
                  </a>
                  <div class="omni-card-text">{esc(truncate(record.description, 240))}</div>
                  <div class="omni-meta">
                    <span>◉ {esc(record.contributor.username if record.contributor else "Unknown")}</span>
                    <span>{esc(record.repository.title if record.repository else "")}</span>
                    <span>{esc(format_date(record.created_at))}</span>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
    else:
        empty_state("No contribution records match",
                    "Try a broader title search or a different domain. Private contributions and "
                    "private repositories are excluded from public listing.", "✦")
    if user is not None:
        with st.expander("＋ Add a contribution to one of your repositories",
                         expanded=not records):
            _create_form(user)
    else:
        st.markdown(
            '<div class="omni-nav-note" style="margin-top:16px">Sign in to add contribution records '
            'to repositories you own or edit.</div>',
            unsafe_allow_html=True,
        )


def _create_form(user) -> None:
    with SessionLocal() as session:
        mine = user_repositories(session, user)
    if not mine:
        st.info("Create a research repository first; contributions belong to a repository.")
        return
    options = [repo.id for repo in mine]
    labels = {repo.id: f"{repo.title} · {repo.visibility}" for repo in mine}
    with st.form("contribution_create_form"):
        repo_id = st.selectbox("Repository", options, format_func=lambda value: labels[value])
        title = st.text_input("Contribution title")
        c1, c2 = st.columns(2)
        with c1:
            ctype = st.selectbox("Contribution type", CONTRIBUTION_TYPES)
            category = st.text_input("Research category", value="")
        with c2:
            research_date = st.text_input("Date or period", placeholder="field season, year, period")
            rights = st.selectbox("Rights / license", LICENSES)
        description = st.text_area("Description", height=110,
                                   help="State what was observed or documented, and its limits.")
        c3, c4 = st.columns(2)
        sources = c3.text_area("Sources & references", height=90)
        provenance = c4.text_area("Provenance", height=90)
        tags_raw = st.text_input("Tags", placeholder="comma-separated")
        visibility = st.radio("Visibility", ["Public", "Private"], horizontal=True,
                              help="Private contributions are visible only inside the repository workspace.")
        submitted = st.form_submit_button("Add contribution record", type="primary")
    if submitted:
        try:
            with session_scope() as session:
                repo = get_repository(session, repository_id=repo_id)
                create_contribution(
                    session, repo, user, title=title, contribution_type=ctype,
                    category=category or repo.domain, description=description,
                    research_date=research_date, sources=sources, provenance=provenance,
                    rights_license=rights, visibility=visibility,
                    tags=tags_raw.split(",") if tags_raw.strip() else [],
                )
            st.success("Contribution recorded with a new repository revision.")
            st.rerun()
        except Exception as exc:
            st.error(str(exc))


def _detail(user, contribution_id: int) -> None:
    with SessionLocal() as session:
        record = get_contribution(session, contribution_id)
        if record is None:
            page_header("Contribution", "Contribution not found", "It may have been removed or the link is incomplete.")
            return
        repo = record.repository
        can_view = (
            repo is not None and not repo.is_deleted and (
                (repo.visibility == "Public" and repo.publication_status == "Published")
                or (user is not None and (repo.owner_id == user.id or any(
                    collab.user_id == user.id for collab in repo.collaborators)))
                or (user is not None and user.role == "administrator")
            )
        )
        if not can_view:
            page_header("Restricted record", "This contribution is not available",
                        "Private and draft research is visible only to its owner, collaborators and administrators.")
            if st.button("Browse public contributions", type="primary"):
                navigate("contributions")
            return
        related_docs = [doc for doc in repo.documents if doc.contribution_id == record.id and doc.is_current]
        st.markdown(
            f"""
            <div class="omni-page-head">
              <div class="omni-kicker">Contribution · {esc(record.contribution_type)}</div>
              <div style="display:flex;flex-wrap:wrap;gap:7px;margin-bottom:8px">
                {badge(record.review_status, "success" if record.review_status in {"Editor Verified", "Community Reviewed"} else "warning")}
                {badge(record.visibility)}{badge("DEMO", "demo") if record.is_demo else ""}
              </div>
              <h1>{esc(record.title)}</h1>
              <p><a href="?page=repository&repo={repo.id}" style="color:#F47721">{esc(repo.title)}</a>
              · {esc(record.contributor.username if record.contributor else "Unknown")} · {esc(format_date(record.created_at))}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if record.is_demo:
            st.warning("DEMONSTRATION DATA — this record is fictional and must not be cited.")
        st.markdown(record.description or "_No description provided._")
        meta = st.columns(4)
        meta[0].caption(f"Category: {record.category or 'Not specified'}")
        meta[1].caption(f"Date / period: {record.research_date or 'Not specified'}")
        meta[2].caption(f"Rights: {record.rights_license}")
        meta[3].caption(f"Status: {record.review_status}")
        if record.sources:
            section_title("Sources & references")
            st.write(record.sources)
        if record.provenance:
            section_title("Provenance")
            st.write(record.provenance)
        if record.tags:
            st.markdown(" ".join(badge(tag.name) for tag in record.tags), unsafe_allow_html=True)
        if related_docs:
            section_title("Linked documents")
            for doc in related_docs:
                st.markdown(
                    f'<div style="border-bottom:1px solid #29292D;padding:8px 0">'
                    f'<b>{esc(doc.original_filename)}</b>'
                    f'<span class="omni-meta"> · {esc(format_date(doc.created_at))}</span></div>',
                    unsafe_allow_html=True,
                )
        st.markdown(
            '<div class="omni-nav-note" style="margin-top:18px">Review status reflects workflow decisions '
            'by repository editors. It is not a guarantee of correctness. No automated tool has verified '
            'this record\'s factual accuracy.</div>',
            unsafe_allow_html=True,
        )
        if st.button("← Back to contributions", key="contrib_back"):
            navigate("contributions")
