"""Navigation helpers and branded sidebar."""
from __future__ import annotations

import streamlit as st

from config.theme import LOGO_MARK_SVG
from core.utilities import initials

NAV_ITEMS = [
    ("dashboard", "Home"),
    ("explore", "Explore"),
    ("repositories", "Research repositories"),
    ("contributions", "Contributions"),
    ("museum", "Digital museum"),
    ("knowledge", "Knowledge graph"),
    ("discussions", "Discussions"),
    ("organizations", "Organizations"),
    ("researchers", "Researchers"),
    ("assistant", "Research assistant"),
    ("analytics", "Analytics"),
    ("settings", "Settings"),
]

PUBLIC_NAV_KEYS = {
    "dashboard", "explore", "repositories", "repository", "contributions", "contribution",
    "museum", "knowledge", "discussions", "discussion", "organizations", "organization",
    "researchers", "researcher", "assistant", "analytics",
}


def navigate(page: str, **params: str) -> None:
    st.query_params.clear()
    st.query_params["page"] = page
    for key, value in params.items():
        if value is not None and value != "":
            st.query_params[key] = str(value)
    st.rerun()


def route_from_query() -> str:
    raw = st.query_params.get("page", "dashboard")
    if isinstance(raw, list):
        raw = raw[0] if raw else "dashboard"
    return str(raw or "dashboard")


def active_group(route: str) -> str:
    if route in {"repository"}:
        return "repositories"
    if route in {"contribution"}:
        return "contributions"
    if route in {"discussion"}:
        return "discussions"
    if route in {"organization"}:
        return "organizations"
    if route in {"researcher"}:
        return "researchers"
    return route


def render_sidebar(user, route: str) -> None:
    with st.sidebar:
        st.markdown(
            f"""
            <div class="omni-brand">
              {LOGO_MARK_SVG}
              <div>
                <div class="omni-brand-name">OMNILOGY</div>
                <div class="omni-brand-tag">One World. Infinite Discoveries.</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown('<div class="omni-side-label">Network</div>', unsafe_allow_html=True)
        active = active_group(route)
        for key, label in NAV_ITEMS:
            if key == "settings" and user is None:
                continue
            is_active = key == active
            if st.button(label, key=f"nav_{key}", use_container_width=True,
                         type="primary" if is_active else "secondary"):
                navigate(key)
        st.markdown('<div class="omni-divider"></div>', unsafe_allow_html=True)
        if user is not None:
            profile = None
            try:
                from database.connection import SessionLocal
                from database.models import User
                with SessionLocal() as session:
                    db_user = session.get(User, user.id)
                    profile = db_user.profile if db_user else None
                    display = (profile.full_name if profile and profile.full_name else db_user.username) if db_user else user.username
            except Exception:
                display = user.username
            role_label = user.role.replace("_", " ").title()
            st.markdown(
                f"""
                <div class="omni-user-chip">
                  <div class="omni-avatar">{initials(display)}</div>
                  <div>
                    <div style="font-size:.83rem;font-weight:700;color:#fff">{display}</div>
                    <div style="font-size:.68rem;color:#77777F">{role_label}</div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="omni-nav-note">You are browsing as a visitor. Sign in to publish research, '
                'join discussions, document museum objects or save your work.</div>',
                unsafe_allow_html=True,
            )
            if st.button("Sign in or create account", key="visitor_signin", use_container_width=True):
                st.session_state["guest_view"] = False
                st.query_params.clear()
                st.rerun()
        st.markdown(
            '<div class="omni-nav-note" style="margin-top:18px">'
            '<b style="color:#D9D9DE">Local-first research</b><br>'
            'Documents are stored as managed files, never as database blobs. '
            'No external AI service is required.</div>',
            unsafe_allow_html=True,
        )
