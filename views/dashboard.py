"""OMNILOGY home dashboard, powered entirely by live database records."""
from __future__ import annotations

import streamlit as st
from sqlalchemy import func, select

from components.cards import badge, demo_notice, empty_state, repository_card, section_title, stat_card
from components.charts import donut
from components.sidebar import navigate
from core.utilities import format_date, truncate
from database.connection import SessionLocal
from database.models import MuseumObject, Repository, ResearchContribution, Revision, User
from services.analytics_service import domain_distribution, public_stats
from services.demo_service import demo_data_present
from services.notification_service import unread_count
from services.repository_service import list_repositories, user_repositories


def _flash() -> None:
    if message := st.session_state.pop("flash_success", None):
        st.success(message)
    if message := st.session_state.pop("flash_warning", None):
        st.warning(message)


def render(user) -> None:
    _flash()
    if user is None:
        _visitor_dashboard()
        return
    with SessionLocal() as session:
        db_user = session.get(User, user.id)
        display = (db_user.profile.full_name if db_user and db_user.profile and db_user.profile.full_name
                   else user.username)
        my_repos = user_repositories(session, user)
        stats = public_stats(session)
        has_demo = demo_data_present(session)
        notifications = unread_count(session, user.id)
        contributions = int(session.scalar(select(func.count()).select_from(ResearchContribution).join(
            Repository, Repository.id == ResearchContribution.repository_id).where(
            ResearchContribution.contributor_id == user.id,
            Repository.is_deleted.is_(False))) or 0)
        recent_activity = session.execute(
            select(Revision, Repository, User)
            .join(Repository, Repository.id == Revision.repository_id)
            .outerjoin(User, User.id == Revision.created_by)
            .where(Repository.visibility == "Public", Repository.publication_status == "Published",
                   Repository.is_deleted.is_(False))
            .order_by(Revision.created_at.desc()).limit(7)
        ).all()
    st.markdown(
        f"""
        <div class="omni-hero">
          <div class="omni-kicker">Research workspace</div>
          <h1>Welcome back,<br>{display.split()[0] if display else user.username}.</h1>
          <p>Your repositories, evidence and collaborations are preserved locally. Continue a record,
          review a proposal, or discover new work across the network.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if has_demo:
        demo_notice("Public network statistics currently include fictional demonstration records. "
                    "They are marked DEMO everywhere and can be removed in settings.")
    cols = st.columns(4)
    with cols[0]:
        stat_card("Your repositories", len(my_repos), "Owned and collaborating")
    with cols[1]:
        stat_card("Your contributions", contributions, "Across all your records")
    with cols[2]:
        stat_card("Unread notifications", notifications, "In-app updates")
    with cols[3]:
        stat_card("Public network research", stats["repositories"], f"{stats['demo_repositories']} demonstration")

    section_title("Quick actions", "Everything writes to the live database")
    action_cols = st.columns(4)
    with action_cols[0]:
        if st.button("＋ Create a repository", type="primary", use_container_width=True, key="dash_create"):
            navigate("repositories", create="1")
    with action_cols[1]:
        if st.button("Add a contribution", use_container_width=True, key="dash_contrib"):
            navigate("contributions", create="1")
    with action_cols[2]:
        if st.button("Document a museum object", use_container_width=True, key="dash_museum"):
            navigate("museum", create="1")
    with action_cols[3]:
        if st.button("Ask the research assistant", use_container_width=True, key="dash_assistant"):
            navigate("assistant")

    left, right = st.columns([1.55, 1], gap="large")
    with left:
        section_title("Your recent repositories", "Private and public")
        if my_repos:
            card_cols = st.columns(2)
            for idx, repo in enumerate(my_repos[:4]):
                with card_cols[idx % 2]:
                    repository_card(repo, show_visibility=True)
                    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
        else:
            empty_state("No research repositories yet",
                        "Create a repository to organize research records, documents and revision history.", "◈")
            if st.button("Create your first repository", type="primary", key="dash_first_repo"):
                navigate("repositories", create="1")
        section_title("Research domain distribution", "Actual public records")
        with SessionLocal() as session:
            domains = domain_distribution(session, include_demo=True)
        if not domains.empty:
            fig = donut(domains["domain"].head(9), domains["records"].head(9), height=350)
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        else:
            st.caption("Domain distribution will appear when public repositories are published.")
    with right:
        section_title("Network activity", "Latest public revisions")
        if recent_activity:
            for revision, repo, actor in recent_activity:
                actor_name = actor.username if actor else "System"
                st.markdown(
                    f"""
                    <div style="border-bottom:1px solid #29292D;padding:10px 0">
                      <div style="font-size:.8rem;color:#E8E8EC;font-weight:600">
                        <a href="?page=repository&repo={repo.id}" style="color:#E8E8EC">{truncate(repo.title, 62)}</a>
                      </div>
                      <div style="font-size:.72rem;color:#8F8F97;margin-top:3px">
                        v{revision.version_number} · {truncate(revision.change_description, 80)}<br>
                        {actor_name} · {format_date(revision.created_at, True)}
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.caption("No public revisions yet.")
        section_title("Featured discoveries", "Published research")
        with SessionLocal() as session:
            featured, _ = list_repositories(session, per_page=3)
        if featured:
            for repo in featured:
                st.markdown(
                    f"""
                    <div class="omni-card" style="margin-bottom:10px;padding:14px 15px">
                      <div>{badge(repo.domain, "accent")} {badge("DEMO", "demo") if repo.is_demo else ""}</div>
                      <a href="?page=repository&repo={repo.id}" style="color:white;text-decoration:none">
                        <div class="omni-card-title" style="font-size:.9rem">{truncate(repo.title, 74)}</div>
                      </a>
                      <div class="omni-card-text">{truncate(repo.description, 100)}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.caption("Published research will be featured here.")


def _visitor_dashboard() -> None:
    with SessionLocal() as session:
        stats = public_stats(session)
        has_demo = demo_data_present(session)
        recent, _ = list_repositories(session, per_page=6)
        domains = domain_distribution(session, include_demo=True)
        museum_objects = list(session.scalars(select(MuseumObject).order_by(
            MuseumObject.created_at.desc()).limit(3)).all())
    st.markdown(
        """
        <div class="omni-hero">
          <div class="omni-kicker">Global research network · visitor view</div>
          <h1>Knowledge about our world,<br><span style="color:#F47721">held in context.</span></h1>
          <p>OMNILOGY connects research repositories, evidence, researchers, museums and the natural
          world. Browse public research. Sign in to contribute or build your own record.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    cols = st.columns(4)
    with cols[0]:
        stat_card("Public repositories", stats["repositories"], f"{stats['demo_repositories']} demonstration")
    with cols[1]:
        stat_card("Contributions", stats["contributions"], "Public evidence records")
    with cols[2]:
        stat_card("Researchers", stats["researchers"], "Registered accounts")
    with cols[3]:
        stat_card("Museum objects", stats["museum_objects"], "Digitally documented")
    if has_demo:
        demo_notice()
    left, right = st.columns([1.6, 1], gap="large")
    with left:
        section_title("Recently published research", "Open to visitors")
        if recent:
            card_cols = st.columns(2)
            for idx, repo in enumerate(recent):
                with card_cols[idx % 2]:
                    repository_card(repo)
                    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
        else:
            empty_state("No public research yet", "Sign in to publish the first repository.", "◇")
    with right:
        section_title("Research domains", "Public records")
        if not domains.empty:
            st.plotly_chart(donut(domains["domain"].head(7), domains["records"].head(7), height=320),
                            use_container_width=True, config={"displayModeBar": False})
        section_title("Digital museum", "Objects & heritage")
        if museum_objects:
            for obj in museum_objects:
                st.markdown(
                    f"""
                    <div class="omni-card" style="margin-bottom:9px;padding:13px 14px">
                      <div>{badge(obj.object_category, "accent")} {badge("DEMO", "demo") if obj.is_demo else ""}</div>
                      <a href="?page=museum&object={obj.id}" style="color:white;text-decoration:none">
                        <div class="omni-card-title" style="font-size:.88rem">{truncate(obj.title, 70)}</div>
                      </a>
                    </div>
                    """, unsafe_allow_html=True,
                )
        else:
            st.caption("Museum records will appear here.")
