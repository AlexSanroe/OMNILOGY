"""First-run setup, local sign-in, registration and public landing."""
from __future__ import annotations

import streamlit as st

from config.constants import APP_DESCRIPTION, APP_NAME, APP_TAGLINE
from config.theme import LOGO_MARK_SVG
from core.authentication import (
    audit,
    authenticate,
    create_first_administrator,
    register_user,
    start_session,
)
from core.validation import ValidationError
from database.connection import SessionLocal, session_scope
from services.analytics_service import public_stats
from services.demo_service import demo_data_present, seed_demo_data
from services.repository_service import list_repositories
from components.cards import demo_notice, empty_state, repository_card


def _brand_block() -> None:
    st.markdown(
        f"""
        <div class="omni-brand" style="margin-bottom:26px">
          {LOGO_MARK_SVG}
          <div>
            <div class="omni-brand-name">OMNILOGY</div>
            <div class="omni-brand-tag">{APP_TAGLINE}</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_first_run() -> None:
    _brand_block()
    st.markdown(
        '<div class="omni-kicker">Secure first-run setup</div>'
        '<h1 style="margin-top:0">Create the platform administrator.</h1>'
        '<p style="color:#A7A7AD;max-width:700px">No default password exists and no administrator password is '
        'hardcoded. The first account you create will hold administrator permissions. You will choose its password.</p>',
        unsafe_allow_html=True,
    )
    with st.container(border=True):
        with st.form("first_run_form"):
            c1, c2 = st.columns(2)
            with c1:
                username = st.text_input("Administrator username", placeholder="e.g. curator")
                full_name = st.text_input("Display name", placeholder="Your name")
            with c2:
                email = st.text_input("Email address", placeholder="you@example.org")
                st.caption("Used only to identify your local account.")
            password = st.text_input("Administrator password", type="password",
                                     help="At least 12 characters with upper case, lower case, a number and a symbol.")
            confirmation = st.text_input("Confirm password", type="password")
            load_demo = st.checkbox(
                "Load clearly labelled fictional demonstration research",
                value=True,
                help="Optional. Can be removed later without deleting genuine records.",
            )
            submitted = st.form_submit_button("Create administrator and open OMNILOGY", type="primary")
        if submitted:
            try:
                with session_scope() as session:
                    admin = create_first_administrator(
                        session, username=username, email=email, password=password,
                        confirmation=confirmation, full_name=full_name,
                    )
                start_session(admin)
                audit("first_run_administrator_created", user_id=admin.id,
                      entity_type="user", entity_id=admin.id,
                      details="Initial local administrator account configured.")
                if load_demo:
                    try:
                        with session_scope() as session:
                            result = seed_demo_data(session)
                        st.session_state["flash_success"] = result["message"]
                    except Exception:
                        from core.logging_config import logger
                        logger.exception("Demo seed failed")
                        st.session_state["flash_warning"] = (
                            "Administrator created, but demonstration data could not be loaded. "
                            "You can retry from Settings → Administration."
                        )
                st.query_params.clear()
                st.query_params["page"] = "dashboard"
                st.rerun()
            except ValidationError as exc:
                st.error(str(exc))
            except Exception:
                from core.logging_config import logger
                logger.exception("First-run setup failed")
                st.error("Setup could not be completed. Check the local log for details (no passwords are logged).")
    st.markdown(
        '<div class="omni-footer" style="margin-top:32px"><span>Local data · SQLite · Files in managed storage</span>'
        '<span>No cloud account required</span></div>',
        unsafe_allow_html=True,
    )


def render_landing() -> None:
    _brand_block()
    with SessionLocal() as session:
        stats = public_stats(session)
        has_demo = demo_data_present(session)
        recent, _total = list_repositories(session, per_page=3)
    st.markdown(
        f"""
        <div class="omni-hero">
          <div class="omni-kicker">Global research knowledge repository · non-technical disciplines</div>
          <h1>One World.<br><span style="color:#F47721">Infinite Discoveries.</span></h1>
          <p>{APP_DESCRIPTION} Open to researchers, students, institutions, museums and independent
          contributors worldwide. Document discoveries, preserve evidence and explore connected
          knowledge through research records, files, maps and linked knowledge. OMNILOGY is not a
          software-development or source-code platform.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    m1, m2, m3, m4 = st.columns(4)
    for column, label, value, note in (
        (m1, "Public repositories", stats["repositories"], f"{stats['demo_repositories']} demonstration"),
        (m2, "Research contributions", stats["contributions"], "Evidence records"),
        (m3, "Researchers", stats["researchers"], "Registered locally"),
        (m4, "Museum objects", stats["museum_objects"], "Digital documentation"),
    ):
        with column:
            st.markdown(
                f'<div class="omni-stat"><div class="omni-stat-label">{label}</div>'
                f'<div class="omni-stat-value">{value:,}</div>'
                f'<div class="omni-stat-note">{note}</div></div>',
                unsafe_allow_html=True,
            )
    st.markdown("<div style='height:22px'></div>", unsafe_allow_html=True)
    left, right = st.columns([1.05, 1], gap="large")
    with left:
        st.markdown("### Enter the network")
        st.caption("Your account is local to this OMNILOGY installation.")
        sign_in_tab, register_tab = st.tabs(["Sign in", "Create account"])
        with sign_in_tab:
            with st.form("landing_login", border=False):
                identity = st.text_input("Username or email", key="landing_identity")
                password = st.text_input("Password", type="password", key="landing_password")
                if st.form_submit_button("Sign in", type="primary", use_container_width=True):
                    with session_scope() as session:
                        user = authenticate(session, identity, password)
                    if user:
                        start_session(user)
                        audit("login", user_id=user.id, entity_type="user", entity_id=user.id)
                        st.query_params["page"] = "dashboard"
                        st.rerun()
                    else:
                        st.error("The username/email or password is incorrect, or the account is inactive.")
            if st.button("Continue as visitor", use_container_width=True, key="landing_guest"):
                st.session_state["guest_view"] = True
                st.query_params["page"] = "dashboard"
                st.rerun()
        with register_tab:
            with st.form("landing_register", border=False):
                c1, c2 = st.columns(2)
                with c1:
                    new_username = st.text_input("Username", key="reg_username")
                    new_email = st.text_input("Email", key="reg_email")
                with c2:
                    new_full_name = st.text_input("Display name", key="reg_full_name")
                    st.caption("Open to independent contributors and students; no institutional "
                               "affiliation is required. Research interests can be added after registration.")
                new_password = st.text_input("Password", type="password", key="reg_password",
                                             help="12+ characters with upper, lower, number and symbol.")
                confirm = st.text_input("Confirm password", type="password", key="reg_confirm")
                accepted = st.checkbox(
                    "I understand that unverified contributions are not established scientific facts.",
                    key="reg_accept",
                )
                if st.form_submit_button("Create free account", type="primary", use_container_width=True):
                    if not accepted:
                        st.error("Please acknowledge the research-status notice.")
                    else:
                        try:
                            with session_scope() as session:
                                user = register_user(
                                    session, username=new_username, email=new_email,
                                    password=new_password, confirmation=confirm,
                                    full_name=new_full_name,
                                )
                            start_session(user)
                            audit("register", user_id=user.id, entity_type="user", entity_id=user.id)
                            st.query_params["page"] = "dashboard"
                            st.rerun()
                        except ValidationError as exc:
                            st.error(str(exc))
    with right:
        st.markdown("### Research, preserved with context")
        st.markdown(
            """
            <div class="omni-card" style="margin-bottom:10px">
              <div class="omni-kicker">Repositories</div>
              <div class="omni-card-title">Organize evidence, not just uploads.</div>
              <div class="omni-card-text">Version history, provenance, review proposals and collaborator access
              travel with the research.</div>
            </div>
            <div class="omni-card" style="margin-bottom:10px">
              <div class="omni-kicker">Discovery</div>
              <div class="omni-card-title">Search documents, places and connected knowledge.</div>
              <div class="omni-card-text">Exact keyword matches and lexical similarity suggestions are clearly
              separated. Similar wording is never presented as scientific agreement.</div>
            </div>
            <div class="omni-card">
              <div class="omni-kicker">Digital museum</div>
              <div class="omni-card-title">Document objects without shipping them.</div>
              <div class="omni-card-text">Record artifacts, fossils, specimens and heritage objects with provenance,
              rights and source research. Physical items never change hands through OMNILOGY.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    if has_demo:
        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
        demo_notice("The public statistics currently include clearly labelled fictional demonstration records.")
    if recent:
        st.markdown("### Recently published research")
        columns = st.columns(3)
        for idx, repo in enumerate(recent):
            with columns[idx]:
                repository_card(repo)
    else:
        empty_state("The network is ready for its first repository",
                    "Sign in and create a research repository to begin.", "◈")
    st.markdown(
        f'<div class="omni-footer"><span><b style="color:#A7A7AD">{APP_NAME}</b> · {APP_TAGLINE}</span>'
        f'<span>Local-first · Windows desktop · No mandatory cloud AI</span></div>', unsafe_allow_html=True,
    )


def render_signin_prompt() -> None:
    st.markdown(
        '<div class="omni-nav-note" style="margin-top:18px">Sign in or create a free local account to access '
        'your research workspace, contributions, settings and private repositories.</div>',
        unsafe_allow_html=True,
    )
    if st.button("Return to sign in", type="primary"):
        st.session_state["guest_view"] = False
        st.query_params.clear()
        st.rerun()
