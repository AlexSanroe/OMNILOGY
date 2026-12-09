"""First-run setup, sign-in, registration, verification and password reset."""
from __future__ import annotations

import secrets

import streamlit as st

from config.constants import APP_DESCRIPTION, APP_NAME, APP_TAGLINE
from config.settings import settings
from config.theme import LOGO_MARK_SVG
from core.authentication import (
    audit,
    authenticate_with_status,
    confirm_email_verification,
    create_first_administrator,
    register_user,
    request_email_verification,
    request_password_reset,
    reset_password_with_token,
    start_session,
)
from core.email_service import EmailDeliveryError
from core.auth_tokens import RESET_PASSWORD, peek_token
from core.rate_limit import (
    allow_registration,
    client_ip,
    clear_login_failures,
    login_is_locked,
    record_login_failure,
    record_registration,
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


def _query_value(name: str) -> str:
    value = st.query_params.get(name, "")
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""
    return str(value or "")


def render_first_run() -> None:
    _brand_block()
    st.markdown(
        '<div class="omni-kicker">Secure first-run setup</div>'
        '<h1 style="margin-top:0">Create the platform administrator.</h1>'
        '<p style="color:#A7A7AD;max-width:700px">No default password exists and no administrator password is '
        'hardcoded. The first account created becomes the platform administrator.</p>',
        unsafe_allow_html=True,
    )
    if settings.is_production and not settings.setup_token:
        st.error("First-run setup is locked. Set OMNILOGY_SETUP_TOKEN in the deployment secrets, "
                 "redeploy, then return to this page.")
        st.stop()

    setup_value = ""
    if settings.setup_token:
        setup_value = st.text_input(
            "Deployment setup token", type="password",
            help="Found in the deployment secrets. It is required only while creating the first administrator.",
            key="setup_token_input",
        )
    with st.container(border=True):
        with st.form("first_run_form"):
            c1, c2 = st.columns(2)
            with c1:
                username = st.text_input("Administrator username", placeholder="e.g. curator")
                full_name = st.text_input("Display name", placeholder="Your name")
            with c2:
                email = st.text_input("Email address", placeholder="you@example.org")
                st.caption("Used for account recovery and verification.")
            password = st.text_input("Administrator password", type="password",
                                     help="At least 12 characters with upper case, lower case, a number and a symbol.")
            confirmation = st.text_input("Confirm password", type="password")
            load_demo = st.checkbox(
                "Load clearly labelled fictional demonstration research",
                value=False,
                help="Optional. Can be removed later without deleting genuine records.",
            )
            submitted = st.form_submit_button("Create administrator and open OMNILOGY", type="primary")
        if submitted:
            if settings.setup_token and not secrets.compare_digest(setup_value, settings.setup_token):
                st.error("The deployment setup token is incorrect.")
                return
            try:
                with session_scope() as session:
                    admin = create_first_administrator(
                        session, username=username, email=email, password=password,
                        confirmation=confirmation, full_name=full_name,
                    )
                start_session(admin)
                audit("first_run_administrator_created", user_id=admin.id,
                      entity_type="user", entity_id=admin.id,
                      details="Initial platform administrator account configured.")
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
                st.error("Setup could not be completed. Check the server log for details (no passwords are logged).")
    st.markdown(
        '<div class="omni-footer" style="margin-top:32px"><span>Secure setup · PostgreSQL · Private object storage</span>'
        '<span>No shared default credentials</span></div>',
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
        (m3, "Researchers", stats["researchers"], "Registered worldwide"),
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
        st.caption("Browse without an account. Sign in to contribute, discuss or manage your research.")
        sign_in_tab, register_tab = st.tabs(["Sign in", "Create account"])
        with sign_in_tab:
            with st.form("landing_login", border=False):
                identity = st.text_input("Username or email", key="landing_identity")
                password = st.text_input("Password", type="password", key="landing_password")
                if st.form_submit_button("Sign in", type="primary", use_container_width=True):
                    ip = client_ip()
                    status = "invalid"
                    user = None
                    with session_scope() as session:
                        if login_is_locked(session, identity, ip):
                            status = "locked"
                        else:
                            user, status = authenticate_with_status(session, identity, password)
                            if user:
                                clear_login_failures(session, identity, ip)
                            elif status == "invalid":
                                record_login_failure(session, identity, ip)
                    if user:
                        start_session(user)
                        audit("login", user_id=user.id, entity_type="user", entity_id=user.id)
                        st.query_params["page"] = "dashboard"
                        st.rerun()
                    elif status == "locked":
                        st.error("Too many failed attempts. Wait a few minutes and try again.")
                    elif status == "unverified":
                        st.warning("Your email address has not been verified yet. "
                                   "Use “Resend verification email” below.")
                    else:
                        st.error("The username/email or password is incorrect, or the account is inactive.")
            link1, link2 = st.columns(2)
            with link1:
                if st.button("Forgot password?", use_container_width=True, key="forgot_password_link"):
                    st.query_params["page"] = "reset"
                    st.rerun()
            with link2:
                if st.button("Resend verification email", use_container_width=True, key="resend_verify_link"):
                    st.query_params["page"] = "verify"
                    st.rerun()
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
                        ip = client_ip()
                        try:
                            with session_scope() as session:
                                if not allow_registration(session, ip):
                                    raise ValidationError("Too many accounts were created from this network. "
                                                          "Try again later.")
                                user = register_user(
                                    session, username=new_username, email=new_email,
                                    password=new_password, confirmation=confirm,
                                    full_name=new_full_name,
                                )
                                record_registration(session, ip)
                            if settings.require_email_verification:
                                email_error = None
                                try:
                                    with session_scope() as session:
                                        request_email_verification(session, new_email, request_ip=ip)
                                except (EmailDeliveryError, Exception) as exc:
                                    email_error = exc
                                    from core.logging_config import logger
                                    logger.warning("Verification email could not be sent: %s",
                                                   type(exc).__name__)
                                if email_error:
                                    st.warning("Your account was created, but the verification email could not "
                                               "be sent. Use “Resend verification email” or contact the operator.")
                                else:
                                    st.success("Account created. Check your email for the verification link "
                                               "before signing in.")
                                st.session_state["pending_verification_email"] = new_email
                            else:
                                start_session(user)
                                audit("register", user_id=user.id, entity_type="user", entity_id=user.id)
                                st.query_params["page"] = "dashboard"
                                st.rerun()
                        except ValidationError as exc:
                            st.error(str(exc))
                        except EmailDeliveryError as exc:
                            st.error(str(exc))
                        except Exception:
                            from core.logging_config import logger
                            logger.exception("Registration failed")
                            st.error("Registration could not be completed. Please try again.")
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
        f'<span>Global research · Private files · No mandatory cloud AI</span></div>', unsafe_allow_html=True,
    )


def render_verify() -> None:
    _brand_block()
    token = _query_value("token")
    st.markdown('<div class="omni-kicker">Account verification</div>'
                '<h1 style="margin-top:0">Confirm your email address.</h1>', unsafe_allow_html=True)
    if token:
        try:
            with session_scope() as session:
                user = confirm_email_verification(session, token)
            audit("email_verified", user_id=user.id, entity_type="user", entity_id=user.id)
            st.success("Your email address is confirmed. You can now sign in.")
            st.query_params.clear()
            if st.button("Continue to sign in", type="primary"):
                st.rerun()
            return
        except ValidationError as exc:
            st.error(str(exc))
    st.caption("Enter the email address used at registration to receive a new verification link.")
    with st.form("verify_request_form"):
        email = st.text_input("Email address", value=st.session_state.pop("pending_verification_email", ""))
        submitted = st.form_submit_button("Send verification link", type="primary")
    if submitted:
        ip = client_ip()
        sent = False
        try:
            with session_scope() as session:
                sent = request_email_verification(session, email, request_ip=ip)
        except EmailDeliveryError as exc:
            st.error(str(exc))
        if sent:
            st.success("If that account is registered and unverified, a verification link has been sent.")
        else:
            st.info("If that account is registered and unverified, a link has been sent. "
                    "Repeated requests are limited; wait an hour before retrying.")
    if st.button("Return to sign in", key="verify_back"):
        st.query_params.clear()
        st.rerun()


def render_reset() -> None:
    _brand_block()
    token = _query_value("token")
    st.markdown('<div class="omni-kicker">Account recovery</div>'
                '<h1 style="margin-top:0">Reset your password.</h1>', unsafe_allow_html=True)
    if token:
        with SessionLocal() as session:
            valid = peek_token(session, token, RESET_PASSWORD)
        if not valid:
            st.error("This reset link is invalid, expired or already used. Request a new one below.")
        with st.form("reset_password_form"):
            new = st.text_input("New password", type="password",
                                help="At least 12 characters with upper case, lower case, a number and a symbol.")
            confirmation = st.text_input("Confirm new password", type="password")
            submitted = st.form_submit_button("Set new password", type="primary")
        if submitted:
            try:
                with session_scope() as session:
                    user = reset_password_with_token(session, token, new, confirmation)
                audit("password_reset", user_id=user.id, entity_type="user", entity_id=user.id)
                st.success("Your password has been reset. All other sessions have been signed out.")
                st.query_params.clear()
                if st.button("Continue to sign in", key="reset_done"):
                    st.rerun()
                return
            except ValidationError as exc:
                st.error(str(exc))
    st.caption("Enter your account email to receive a single-use reset link. "
               "The response is the same whether or not an account exists.")
    with st.form("reset_request_form"):
        email = st.text_input("Email address")
        submitted = st.form_submit_button("Send password reset link", type="primary")
    if submitted:
        ip = client_ip()
        with session_scope() as session:
            try:
                request_password_reset(session, email, request_ip=ip)
            except EmailDeliveryError:
                pass
        st.success("If an active account exists for that address, a reset link has been sent.")
    if st.button("Return to sign in", key="reset_back"):
        st.query_params.clear()
        st.rerun()


def render_signin_prompt() -> None:
    st.markdown(
        '<div class="omni-nav-note" style="margin-top:18px">Sign in or create a free account to access '
        'your research workspace, contributions, settings and private repositories.</div>',
        unsafe_allow_html=True,
    )
    if st.button("Return to sign in", type="primary"):
        st.session_state["guest_view"] = False
        st.query_params.clear()
        st.rerun()
