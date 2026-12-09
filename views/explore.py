"""Unified public search and side-by-side research comparison."""
from __future__ import annotations

import datetime as dt

import streamlit as st
from sqlalchemy import select

from components.cards import (
    badge,
    empty_state,
    esc,
    page_header,
    section_title,
)
from config.constants import DOMAINS
from database.connection import SessionLocal
from database.models import Repository
from services.comparison_service import compare_records
from services.search_service import search_research


def render(user) -> None:
    page_header(
        "Discovery",
        "Search the public research network",
        "Search titles, descriptions, tags and extracted document text. Exact keyword matches and "
        "lexical similarity suggestions are labelled separately. Similar wording is not evidence of "
        "scientific agreement.",
    )
    search_tab, compare_tab = st.tabs(["Search research", "Compare records"])
    with search_tab:
        _search_tab(user)
    with compare_tab:
        _compare_tab(user)


def _search_tab(user) -> None:
    default_query = st.query_params.get("q", "")
    if isinstance(default_query, list):
        default_query = default_query[0] if default_query else ""
    with st.form("explore_search_form"):
        c1, c2 = st.columns([2.6, 1])
        with c1:
            query = st.text_input("Search terms", value=default_query,
                                  placeholder="e.g. stratigraphy pottery, oral history consent, fossil preparation")
        with c2:
            st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
            submitted = st.form_submit_button("Search network", type="primary", use_container_width=True)
        f1, f2, f3, f4 = st.columns(4)
        with f1:
            domain = st.selectbox("Domain", ["All domains"] + DOMAINS, key="explore_domain")
        with f2:
            author = st.text_input("Author", placeholder="name or username", key="explore_author")
        with f3:
            tag = st.text_input("Tag", placeholder="e.g. herbarium", key="explore_tag")
        with f4:
            date_range = st.date_input(
                "Published between",
                value=(),
                key="explore_dates",
                help="Optional. Leave empty for all publication years.",
            )
    date_from = date_to = None
    if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
        date_from = dt.datetime.combine(date_range[0], dt.time.min)
        date_to = dt.datetime.combine(date_range[1], dt.time.max)
    if submitted:
        st.query_params["q"] = query.strip()
    with SessionLocal() as session:
        hits, meta = search_research(
            session,
            query,
            domain=None if domain == "All domains" else domain,
            author=author,
            tag=tag,
            date_from=date_from,
            date_to=date_to,
            limit=30,
        )
    if meta.get("query_terms"):
        st.markdown(
            f'<div class="omni-nav-note">Query terms: <b>{esc(", ".join(meta["query_terms"]))}</b>'
            + (f' · curated term expansion: {esc(", ".join(meta["expanded_terms"]))}'
               if meta.get("expanded_terms") else "")
            + f' · {meta.get("total_candidates", 0):,} public candidate records</div>',
            unsafe_allow_html=True,
        )
    if meta.get("disclaimer"):
        st.caption(meta["disclaimer"])
    exact = [hit for hit in hits if hit.match_type == "Exact keyword match"]
    similar = [hit for hit in hits if hit.match_type != "Exact keyword match"]
    if not hits:
        empty_state(
            "No public research matched",
            "Try fewer or broader terms. Private, draft and archived records are never included in discovery. "
            "No match is not a negative research finding.",
            "⌕",
        )
    if exact:
        section_title("Exact keyword matches", f"{len(exact)} records contain the search terms")
        for hit in exact:
            _hit_card(hit)
    if similar:
        section_title("Similarity-based suggestions", "TF-IDF lexical similarity, not scientific agreement")
        for hit in similar:
            _hit_card(hit)
    st.markdown(
        '<div class="omni-nav-note" style="margin-top:18px">Search runs locally on this computer. '
        'No external search service receives your query. Document text is extracted only from files '
        'you or other researchers uploaded.</div>',
        unsafe_allow_html=True,
    )


def _hit_card(hit) -> None:
    repo = hit.repository
    terms = ", ".join(hit.matched_terms[:8]) if hit.matched_terms else "surface form"
    st.markdown(
        f"""
        <div class="omni-card">
          <div>{badge(hit.match_type, "accent" if hit.match_type == "Exact keyword match" else "")}
          {badge(repo.domain, "accent")}{badge("DEMO", "demo") if repo.is_demo else ""}</div>
          <a href="?page=repository&repo={repo.id}" style="color:inherit;text-decoration:none">
            <div class="omni-card-title">{esc(repo.title)}</div>
          </a>
          <div class="omni-card-text">{esc(hit.excerpt or repo.description)}</div>
          <div class="omni-meta">
            <span>Matched: {esc(terms)}</span>
            <span class="omni-score">{hit.score:.0%} lexical similarity</span>
            <span>{esc(repo.publication_status)}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _compare_tab(user) -> None:
    st.markdown(
        "Select two to five published public records. OMNILOGY compares metadata and extracted text, "
        "reports shared vocabulary and highlights lexically overlapping passages. It does not judge "
        "which research is correct."
    )
    with SessionLocal() as session:
        repos = list(session.scalars(
            select(Repository).where(
                Repository.visibility == "Public",
                Repository.publication_status == "Published",
                Repository.is_deleted.is_(False),
            ).order_by(Repository.title).limit(300)
        ).all())
    if len(repos) < 2:
        empty_state("Not enough public records to compare",
                    "At least two published public repositories are required.", "⇄")
        return
    options = [repo.id for repo in repos]
    labels = {repo.id: f"{repo.title} · {repo.domain}" for repo in repos}
    selected = st.multiselect(
        "Records to compare", options, format_func=lambda value: labels[value],
        max_selections=5, key="compare_selection",
    )
    if st.button("Compare selected records", type="primary", key="compare_button"):
        try:
            with SessionLocal() as session:
                result = compare_records(session, selected, user)
            st.session_state["compare_result_ids"] = selected
            st.session_state["compare_result_signature"] = tuple(selected)
        except Exception as exc:
            st.error(str(exc))
            return
    signature = st.session_state.get("compare_result_signature")
    if not signature or list(signature) != selected:
        if signature is None:
            st.caption("Choose records and run a comparison to see results here.")
        return
    with SessionLocal() as session:
        try:
            result = compare_records(session, list(signature), user)
        except Exception as exc:
            st.error(str(exc))
            return
    st.warning(result.disclaimer)
    cols = st.columns(len(result.records))
    for column, record in zip(cols, result.records):
        with column:
            st.markdown(
                f"""
                <div class="omni-card" style="height:100%">
                  <div>{badge(record.domain, "accent")}</div>
                  <div class="omni-card-title" style="font-size:.9rem">{esc(record.title)}</div>
                  <div class="omni-card-text">{esc(record.author)}</div>
                  <div class="omni-meta"><span>{esc(record.source_filename)}</span></div>
                </div>
                """,
                unsafe_allow_html=True,
            )
    if result.pairwise:
        section_title("Pairwise lexical similarity", "Shared vocabulary only")
        st.dataframe(
            [{
                "Record A": row["left"],
                "Record B": row["right"],
                "Similarity": f"{row['similarity']:.0%}",
                "Shared keywords": ", ".join(row.get("shared_keywords", [])[:8]),
            } for row in result.pairwise],
            use_container_width=True, hide_index=True,
        )
    if result.shared_keywords:
        st.markdown("**Shared vocabulary across the selection**")
        st.markdown(" ".join(badge(term) for term in result.shared_keywords[:24]), unsafe_allow_html=True)
    if result.overlapping_passages:
        section_title("Lexically overlapping passages", "Quoted verbatim from indexed text")
        for match in result.overlapping_passages[:8]:
            with st.expander(f"{match.similarity:.0%} · {match.left_title[:48]} ↔ {match.right_title[:48]}"):
                st.markdown(f"**{esc(match.left_title)}**")
                st.markdown(f'<div class="omni-source">{esc(match.left_passage)}</div>', unsafe_allow_html=True)
                st.markdown(f"**{esc(match.right_title)}**")
                st.markdown(f'<div class="omni-source">{esc(match.right_passage)}</div>', unsafe_allow_html=True)
    else:
        st.caption("No sufficiently similar passage pairs were found in the selected texts.")
