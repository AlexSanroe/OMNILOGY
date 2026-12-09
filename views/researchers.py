"""Researcher directory and public profile pages."""
from __future__ import annotations

import streamlit as st

from components.cards import empty_state, esc, page_header, repository_card, section_title
from components.sidebar import navigate
from core.utilities import format_date
from database.connection import SessionLocal
from services.researcher_service import (
    avatar_bytes,
    get_profile_user,
    list_researchers,
    public_profile_stats,
    public_repositories_for_user,
)


def render(user) -> None:
    value = st.query_params.get("username")
    if isinstance(value, list):
        value = value[0] if value else None
    if value:
        _detail(user, str(value))
    else:
        _list(user)


def _list(user) -> None:
    page_header(
        "Researchers",
        "People building the research record",
        "Profiles are self-described. Institutional affiliations appear only after the researcher joins "
        "that organization; OMNILOGY does not independently verify identity or credentials.",
    )
    search = st.text_input("Search researchers", key="researcher_search",
                           placeholder="name, username or research interest")
    with SessionLocal() as session:
        people = list_researchers(session, search=search)
        counts = {}
        for person in people:
            counts[person.id] = public_profile_stats(session, person)
    st.caption(f"{len(people):,} active accounts")
    if people:
        cols = st.columns(3)
        for idx, person in enumerate(people):
            profile = person.profile
            display = profile.full_name if profile and profile.full_name else person.username
            avatar = avatar_bytes(profile)
            with cols[idx % 3]:
                avatar_html = (f'<img src="data:image/png;base64,{_b64(avatar)}" '
                               f'style="width:64px;height:64px;border-radius:50%;object-fit:cover;border:1px solid #303035">'
                               if avatar else f'<div class="omni-avatar" style="width:64px;height:64px;font-size:1.2rem">'
                                              f'{esc((display or "?")[:1].upper())}</div>')
                stats = counts.get(person.id, {})
                st.markdown(
                    f"""
                    <div class="omni-card">
                      <div style="display:flex;gap:12px;align-items:center;margin-bottom:10px">
                        {avatar_html}
                        <div>
                          <a href="?page=researcher&username={esc(person.username)}" style="color:white;text-decoration:none">
                            <div class="omni-card-title" style="font-size:1rem;margin:0">{esc(display)}</div>
                          </a>
                          <div style="font-size:.72rem;color:#8F8F97">@{esc(person.username)}
                          {(' · ' + esc(profile.organization.name)) if profile and profile.organization else ''}</div>
                        </div>
                      </div>
                      <div class="omni-card-text">{esc((profile.research_interests if profile else '') or 'Research interests not listed.')}</div>
                      <div class="omni-meta">
                        <span>{stats.get('public_repositories', 0)} public repositories</span>
                        <span>{stats.get('public_contributions', 0)} contributions</span>
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
    else:
        empty_state("No researchers found", "Try a broader name or research-interest search.", "◉")


def _b64(data: bytes) -> str:
    import base64
    return base64.b64encode(data).decode("ascii")


def _detail(viewer, username: str) -> None:
    with SessionLocal() as session:
        person = get_profile_user(session, username)
        if person is None:
            page_header("Researcher", "Researcher not found", "The account may be inactive or the link incomplete.")
            if st.button("Browse researchers", type="primary"):
                navigate("researchers")
            return
        profile = person.profile
        stats = public_profile_stats(session, person)
        repos = public_repositories_for_user(session, person.id)
        contribution_count = stats.get("public_contributions", 0)
        display = profile.full_name if profile and profile.full_name else person.username
        avatar = avatar_bytes(profile)
        memberships = [(m.organization, m.role) for m in person.memberships if m.organization]
        is_self = bool(viewer and viewer.id == person.id)
        avatar_html = (f'<img src="data:image/png;base64,{_b64(avatar)}" '
                       f'style="width:96px;height:96px;border-radius:50%;object-fit:cover;border:1px solid #303035">'
                       if avatar else f'<div class="omni-avatar" style="width:96px;height:96px;font-size:2rem">'
                                      f'{esc((display or "?")[:1].upper())}</div>')
    st.markdown(
        f"""
        <div class="omni-page-head">
          <div class="omni-kicker">Researcher profile</div>
          <div style="display:flex;gap:18px;align-items:center;flex-wrap:wrap">
            {avatar_html}
            <div>
              <h1 style="margin:.1em 0">{esc(display)}</h1>
              <p style="margin:0">@{esc(person.username)}
              {(' · ' + esc(profile.organization.name)) if profile and profile.organization else ''}
              · Joined {esc(format_date(person.created_at))}</p>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if person.username.startswith("demo_") and person.email.endswith("@example.invalid"):
        st.warning("DEMONSTRATION ACCOUNT — fictional researcher used only to demonstrate OMNILOGY.")
    left, right = st.columns([1.5, 1], gap="large")
    with left:
        if profile and profile.bio:
            st.markdown(profile.bio)
        else:
            st.caption("This researcher has not added a biography.")
        section_title("Research interests")
        if profile and profile.research_interests:
            st.markdown(profile.research_interests)
        else:
            st.caption("No research interests listed.")
        section_title("Public repositories", f"{len(repos)} published")
        if repos:
            for repo in repos:
                repository_card(repo)
        else:
            st.caption("No published public repositories.")
    with right:
        st.markdown(
            f"""
            <div class="omni-card">
              <div class="omni-stat-label">Public record</div>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:10px;font-size:.82rem">
                <div><span style="color:#8F8F97">Repositories</span><br>{stats.get('public_repositories', 0)}</div>
                <div><span style="color:#8F8F97">Contributions</span><br>{contribution_count}</div>
                <div><span style="color:#8F8F97">Location</span><br>{esc(profile.location if profile and profile.location else 'Not listed')}</div>
                <div><span style="color:#8F8F97">ORCID</span><br>{esc(profile.orcid if profile and profile.orcid else 'Not listed')}</div>
              </div>
              {f'<div style="margin-top:12px;font-size:.82rem"><span style="color:#8F8F97">Website</span><br><a href="{esc(profile.website)}" style="color:#F47721">{esc(profile.website)}</a></div>' if profile and profile.website else ''}
            </div>
            """,
            unsafe_allow_html=True,
        )
        if stats.get("demo_owned_repositories"):
            st.caption(f"{stats['demo_owned_repositories']} demonstration repositories are excluded from genuine output counts.")
        if memberships:
            section_title("Affiliations", "Joined organizations")
            for org, role in memberships:
                st.markdown(
                    f'<div style="border-bottom:1px solid #29292D;padding:8px 0">'
                    f'<a href="?page=organization&org={org.id}" style="color:#EDEDF0;font-weight:600">{esc(org.name)}</a>'
                    f'<span class="omni-badge" style="margin-left:8px">{esc(role)}</span></div>',
                    unsafe_allow_html=True,
                )
        if is_self:
            if st.button("Edit my profile", type="primary", key="researcher_self_edit"):
                navigate("settings")
    if st.button("← Back to researchers", key="researcher_back"):
        navigate("researchers")
