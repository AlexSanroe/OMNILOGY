"""Top navigation with global discovery search, notifications and account menu."""
from __future__ import annotations

import streamlit as st

from core.authentication import end_session
from database.connection import SessionLocal
from database.models import User
from services.notification_service import list_notifications, mark_all_read, unread_count
from components.sidebar import navigate


def render_header(user) -> None:
    with st.container():
        left, mid, right = st.columns([1.55, 2.5, 1.8], vertical_alignment="center")
        with left:
            label = "Research network" if user else "Visitor access"
            st.markdown(
                f'<div class="omni-topbar-title"><b>OMNILOGY</b> / {label}</div>',
                unsafe_allow_html=True,
            )
        with mid:
            with st.form("global_search_form", clear_on_submit=False, border=False):
                query = st.text_input(
                    "Global research search",
                    value=st.query_params.get("q", ""),
                    placeholder="Search research, places, species, authors…",
                    label_visibility="collapsed",
                    key="global_search_input",
                )
                submitted = st.form_submit_button("Search", type="primary")
            if submitted:
                navigate("explore", q=query.strip())
        with right:
            if user is None:
                if st.button("Sign in", key="header_signin", type="primary", use_container_width=True):
                    st.session_state["guest_view"] = False
                    st.query_params.clear()
                    st.rerun()
            else:
                action_cols = st.columns([1.25, .8, 1.15], vertical_alignment="center")
                with action_cols[0]:
                    if st.button("＋ Create research", key="header_create", type="primary",
                                 use_container_width=True):
                        navigate("repositories", create="1")
                with action_cols[1]:
                    _notification_control(user)
                with action_cols[2]:
                    _account_menu(user)


def _notification_control(user) -> None:
    with SessionLocal() as session:
        unread = unread_count(session, user.id)
        notifications = list_notifications(session, user.id, 8)
        items = [
            {"title": n.title, "message": n.message, "link": n.link, "read": n.is_read,
             "created": n.created_at}
            for n in notifications
        ]
    with st.popover(f"◔ {unread}" if unread else "◔", use_container_width=True):
        st.markdown("**Notifications**")
        if not items:
            st.caption("No notifications yet.")
        for item in items:
            weight = "600" if not item["read"] else "400"
            st.markdown(
                f"<div style='border-bottom:1px solid #2A2A2E;padding:8px 0'>"
                f"<div style='font-size:.8rem;font-weight:{weight};color:#EDEDF0'>{item['title']}</div>"
                f"<div style='font-size:.7rem;color:#8A8A92'>{item['message'][:180]}</div></div>",
                unsafe_allow_html=True,
            )
        if items:
            if st.button("Mark all as read", key="notif_read_all", use_container_width=True):
                with SessionLocal() as session:
                    mark_all_read(session, user.id)
                    session.commit()
                st.rerun()


def _account_menu(user) -> None:
    with st.popover("◉ Profile", use_container_width=True):
        with SessionLocal() as session:
            db_user = session.get(User, user.id)
            display = (db_user.profile.full_name if db_user and db_user.profile and db_user.profile.full_name
                       else user.username)
        st.markdown(f"**{display}**")
        st.caption(f"@{user.username} · {user.role.title()}")
        if st.button("View my public profile", key="menu_profile", use_container_width=True):
            navigate("researcher", username=user.username)
        if st.button("Account settings", key="menu_settings", use_container_width=True):
            navigate("settings")
        if st.button("Sign out", key="menu_logout", use_container_width=True):
            end_session()
            st.session_state["guest_view"] = False
            st.query_params.clear()
            st.rerun()
