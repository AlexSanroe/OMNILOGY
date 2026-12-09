"""OMNILOGY application entry point and route shell."""
from __future__ import annotations

import streamlit as st

from config.settings import settings
from config.theme import GLOBAL_CSS
from core.authentication import get_current_user, users_exist
from database.connection import SessionLocal
from database.initialization import init_db

st.set_page_config(
    page_title="OMNILOGY — One World. Infinite Discoveries.",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        "Get help": None,
        "Report a bug": None,
        "About": "OMNILOGY — Global research publishing, discovery and knowledge network.",
    },
)
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)


if settings.is_production:
    _issues = settings.production_issues()
    if _issues:
        st.error("This deployment is not fully configured for production and is intentionally locked.")
        for _issue in _issues:
            st.caption(f"• {_issue}")
        st.stop()


@st.cache_resource(show_spinner=False)
def _prepare_database() -> bool:
    init_db()
    return True


try:
    _prepare_database()
except Exception:
    from core.logging_config import logger
    logger.exception("Database initialization failed")
    st.error("The research database is temporarily unavailable. Please try again shortly.")
    st.caption("If you operate this deployment, check the database service and application logs.")
    st.stop()

with SessionLocal() as _session:
    _has_users = users_exist(_session)

if not _has_users:
    from views.auth import render_first_run
    render_first_run()
    st.stop()

_requested = st.query_params.get("page", "")
if isinstance(_requested, (list, tuple)):
    _requested = _requested[0] if _requested else ""
if _requested == "verify":
    from views.auth import render_verify
    render_verify()
    st.stop()
if _requested == "reset":
    from views.auth import render_reset
    render_reset()
    st.stop()

current_user = get_current_user()
guest_view = bool(st.session_state.get("guest_view", False))

if current_user is None and not guest_view:
    from views.auth import render_landing
    render_landing()
    st.stop()

from components.header import render_header
from components.sidebar import render_sidebar, route_from_query
from views import (
    analytics,
    assistant,
    contributions,
    dashboard,
    discussions,
    explore,
    knowledge_graph,
    museum,
    organizations,
    repositories,
    researchers,
    settings as settings_page,
)

route = route_from_query()

if current_user is not None:
    render_sidebar(current_user, route)
else:
    render_sidebar(None, route)

render_header(current_user)

PUBLIC_ROUTES = {
    "dashboard", "explore", "repositories", "repository", "contributions", "contribution",
    "museum", "knowledge", "discussions", "discussion", "organizations", "organization",
    "researchers", "researcher", "analytics", "assistant",
}
PROTECTED_ROUTES = {"settings"}
VALID_ROUTES = PUBLIC_ROUTES | PROTECTED_ROUTES

if route not in VALID_ROUTES:
    route = "dashboard"
if current_user is None and route in PROTECTED_ROUTES:
    st.warning("Sign in to access account settings and private workspace features.")
    from views.auth import render_signin_prompt
    render_signin_prompt()
    st.stop()

route_map = {
    "dashboard": dashboard.render,
    "explore": explore.render,
    "repositories": repositories.render,
    "repository": repositories.render,
    "contributions": contributions.render,
    "contribution": contributions.render,
    "museum": museum.render,
    "knowledge": knowledge_graph.render,
    "discussions": discussions.render,
    "discussion": discussions.render,
    "organizations": organizations.render,
    "organization": organizations.render,
    "researchers": researchers.render,
    "researcher": researchers.render,
    "assistant": assistant.render,
    "analytics": analytics.render,
    "settings": settings_page.render,
}

try:
    route_map[route](current_user)
except PermissionError as exc:
    st.error(str(exc))
    st.caption("If you believe this is an error, contact an OMNILOGY administrator.")
except Exception:  # show a safe error without secrets or stack traces
    from core.logging_config import logger
    logger.exception("Unhandled page error on route=%s", route)
    st.error("Something went wrong while loading this page. The error was logged locally.")
    st.caption("Try refreshing the page. If the problem continues, consult data/logs/omnology.log.")

_storage_label = "Private object storage" if settings.storage_backend == "r2" else "Local managed files"
_host_label = "Global research network" if settings.is_production else "Local research network"
st.markdown(
    f"""
    <div class="omni-footer">
      <span><b style="color:#A7A7AD">OMNILOGY</b> · One World. Infinite Discoveries.</span>
      <span>{_host_label} · {_storage_label} · {settings.environment}</span>
    </div>
    """,
    unsafe_allow_html=True,
)
