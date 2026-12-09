"""Research organizations, memberships and institutional pages."""
from __future__ import annotations

import streamlit as st

from components.cards import badge, empty_state, esc, page_header, repository_card, section_title
from components.sidebar import navigate
from config.constants import ORGANIZATION_TYPES
from core.utilities import format_date, truncate
from database.connection import SessionLocal, session_scope
from services.organization_service import (
    create_organization,
    get_organization,
    join_organization,
    leave_organization,
    list_organizations,
    public_repositories_for_organization,
    update_organization,
)


def render(user) -> None:
    value = st.query_params.get("org")
    if isinstance(value, list):
        value = value[0] if value else None
    try:
        org_id = int(value) if value else None
    except (TypeError, ValueError):
        org_id = None
    if org_id:
        _detail(user, org_id)
    else:
        _list(user)


def _list(user) -> None:
    page_header(
        "Organizations",
        "Institutions, groups and research communities",
        "Organizations group researchers and repositories. Verification is an administrative review of "
        "the local record only; it is not an external accreditation.",
    )
    c1, c2 = st.columns([2, 1.2])
    with c1:
        search = st.text_input("Search organizations", key="org_search")
    with c2:
        org_type = st.selectbox("Organization type", ["All types"] + ORGANIZATION_TYPES, key="org_type_filter")
    with SessionLocal() as session:
        orgs = list_organizations(session, search=search,
                                  org_type=None if org_type == "All types" else org_type)
    st.caption(f"{len(orgs):,} organizations")
    if orgs:
        cols = st.columns(3)
        for idx, org in enumerate(orgs):
            with cols[idx % 3]:
                st.markdown(
                    f"""
                    <div class="omni-card">
                      <div>{badge(org.org_type, "accent")}
                      {badge("Verified", "success") if org.verified else ""}
                      {badge("DEMO", "demo") if org.is_demo else ""}</div>
                      <a href="?page=organization&org={org.id}" style="color:inherit;text-decoration:none">
                        <div class="omni-card-title">{esc(org.name)}</div>
                      </a>
                      <div class="omni-card-text">{esc(truncate(org.description, 150))}</div>
                      <div class="omni-meta">
                        <span>{len(org.members)} members</span>
                        <span>{len(org.repositories)} repositories</span>
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
    else:
        empty_state("No organizations found", "Try a different search or create a new organization.", "U")
    if user is not None:
        with st.expander("＋ Create an organization"):
            _create_form(user)
    else:
        st.markdown(
            '<div class="omni-nav-note" style="margin-top:16px">Sign in to create or join an organization.</div>',
            unsafe_allow_html=True,
        )


def _create_form(user) -> None:
    with st.form("org_create_form"):
        name = st.text_input("Organization name")
        c1, c2 = st.columns(2)
        with c1:
            org_type = st.selectbox("Organization type", ORGANIZATION_TYPES)
            country = st.text_input("Country / region")
        with c2:
            website = st.text_input("Website", placeholder="https://example.org")
            contact_email = st.text_input("Contact email")
        description = st.text_area("Description", height=100)
        if st.form_submit_button("Create organization", type="primary"):
            try:
                with session_scope() as session:
                    org = create_organization(session, user, name=name, org_type=org_type,
                                              description=description, country=country,
                                              website=website, contact_email=contact_email)
                    new_id = org.id
                st.session_state["flash_success"] = "Organization created. You are recorded as its founder."
                navigate("organization", org=new_id)
            except Exception as exc:
                st.error(str(exc))


def _detail(user, org_id: int) -> None:
    with SessionLocal() as session:
        org = get_organization(session, organization_id=org_id)
        if org is None:
            page_header("Organization", "Organization not found", "It may have been removed.")
            if st.button("Browse organizations", type="primary"):
                navigate("organizations")
            return
        members = sorted(org.members, key=lambda member: (member.role != "Founder", member.user.username if member.user else ""))
        is_member = bool(user and any(member.user_id == user.id for member in members))
        can_edit = bool(user and (org.created_by == user.id or user.role in {"administrator", "moderator"}))
        repos = public_repositories_for_organization(session, org)
        st.markdown(
            f"""
            <div class="omni-page-head">
              <div class="omni-kicker">{esc(org.org_type)}</div>
              <div style="display:flex;flex-wrap:wrap;gap:7px;margin-bottom:8px">
                {badge(org.org_type, "accent")}{badge("Verified", "success") if org.verified else ""}
                {badge("DEMO", "demo") if org.is_demo else ""}
              </div>
              <h1>{esc(org.name)}</h1>
              <p>{esc(org.country or 'Location not specified')} · Created {esc(format_date(org.created_at))}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if org.is_demo:
            st.warning("DEMONSTRATION ORGANIZATION — fictional institutional record.")
        left, right = st.columns([1.5, 1], gap="large")
        with left:
            st.markdown(org.description or "_No description provided._")
            if org.website:
                st.markdown(f"**Website:** [{esc(org.website)}]({esc(org.website)})")
            if org.contact_email:
                st.caption(f"Contact: {org.contact_email}")
            section_title("Public repositories", f"{len(repos)} published")
            if repos:
                for repo in repos:
                    repository_card(repo)
            else:
                st.caption("No public repositories are associated with this organization.")
        with right:
            section_title("Members", f"{len(members)} recorded")
            for member in members:
                person = member.user
                if person is None:
                    continue
                profile = person.profile
                display = profile.full_name if profile and profile.full_name else person.username
                st.markdown(
                    f'<div style="border-bottom:1px solid #29292D;padding:8px 0">'
                    f'<a href="?page=researcher&username={esc(person.username)}" '
                    f'style="color:#EDEDF0;font-weight:600">{esc(display)}</a>'
                    f'<span class="omni-badge" style="margin-left:8px">{esc(member.role)}</span></div>',
                    unsafe_allow_html=True,
                )
            if user is None:
                st.caption("Sign in to join this organization.")
            elif is_member:
                if org.created_by != user.id:
                    if st.button("Leave organization", key=f"leave_org_{org.id}"):
                        try:
                            with session_scope() as session:
                                db_org = get_organization(session, organization_id=org.id)
                                leave_organization(session, db_org, user)
                            st.success("You left the organization.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))
            else:
                if st.button("Join organization", type="primary", key=f"join_org_{org.id}"):
                    try:
                        with session_scope() as session:
                            db_org = get_organization(session, organization_id=org.id)
                            join_organization(session, db_org, user)
                        st.success("Membership recorded.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
        if can_edit:
            with st.expander("Organization settings"):
                with st.form(f"org_edit_{org.id}"):
                    name = st.text_input("Name", value=org.name)
                    org_type_value = st.selectbox("Type", ORGANIZATION_TYPES,
                                                  index=ORGANIZATION_TYPES.index(org.org_type)
                                                  if org.org_type in ORGANIZATION_TYPES else 0)
                    description = st.text_area("Description", value=org.description, height=100)
                    c1, c2 = st.columns(2)
                    country = c1.text_input("Country / region", value=org.country)
                    website = c2.text_input("Website", value=org.website)
                    contact_email = st.text_input("Contact email", value=org.contact_email)
                    changes = {
                        "name": name, "org_type": org_type_value, "description": description,
                        "country": country, "website": website, "contact_email": contact_email,
                    }
                    if user.role in {"administrator", "moderator"}:
                        changes["verified"] = st.checkbox("Mark organization verified (administrative review only)",
                                                          value=org.verified)
                    if st.form_submit_button("Save organization", type="primary"):
                        try:
                            with session_scope() as session:
                                db_org = get_organization(session, organization_id=org.id)
                                update_organization(session, db_org, user, changes)
                            st.success("Organization updated.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))
        if st.button("← Back to organizations", key="org_back"):
            navigate("organizations")
