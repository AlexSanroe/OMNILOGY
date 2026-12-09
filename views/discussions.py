"""Research discussions, questions, answers and community moderation."""
from __future__ import annotations

import streamlit as st
from sqlalchemy import select

from components.cards import badge, empty_state, esc, page_header, section_title
from components.sidebar import navigate
from core.authentication import audit
from core.permissions import can_moderate
from core.utilities import format_date
from database.connection import SessionLocal, session_scope
from database.models import DiscussionComment, Repository
from services.collaboration_service import (
    accept_answer,
    add_comment,
    can_manage_discussion,
    can_moderate_discussion,
    can_view_discussion,
    create_discussion,
    get_discussion,
    list_discussions,
    moderate_comment,
    report_content,
    set_discussion_locked,
    set_discussion_status,
)


def render(user) -> None:
    value = st.query_params.get("discussion")
    if isinstance(value, list):
        value = value[0] if value else None
    try:
        discussion_id = int(value) if value else None
    except (TypeError, ValueError):
        discussion_id = None
    if discussion_id:
        _detail(user, discussion_id)
    else:
        _list(user)


def _list(user) -> None:
    page_header(
        "Discussions",
        "Questions, evidence and disagreement",
        "Discussions host research questions and community exchange. A marked answer reflects the "
        "asker's judgement, not universal scientific consensus.",
    )
    search = st.text_input("Search discussions", key="discussion_search",
                           placeholder="title or opening message")
    with SessionLocal() as session:
        discussions = list_discussions(session, search=search, limit=60)
    st.caption(f"{len(discussions):,} visible discussions")
    if discussions:
        for discussion in discussions:
            repo_label = discussion.repository.title if discussion.repository else "General network"
            st.markdown(
                f"""
                <div class="omni-card">
                  <div>{badge("Question" if discussion.is_question else "Discussion", "accent")}
                  {badge(discussion.status, "success" if discussion.status == "Answered" else "")}
                  {badge("Locked") if discussion.is_locked else ""}</div>
                  <a href="?page=discussion&discussion={discussion.id}" style="color:inherit;text-decoration:none">
                    <div class="omni-card-title">{esc(discussion.title)}</div>
                  </a>
                  <div class="omni-card-text">{esc(discussion.body[:220])}</div>
                  <div class="omni-meta">
                    <span>◉ {esc(discussion.author.username if discussion.author else "Unknown")}</span>
                    <span>{esc(repo_label)}</span>
                    <span>{len(discussion.comments)} replies</span>
                    <span>{esc(format_date(discussion.updated_at))}</span>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
    else:
        empty_state("No discussions found", "Start the first research question or try a broader search.", "◌")
    if user is not None:
        with st.expander("＋ Start a discussion", expanded=not discussions):
            _create_form(user)
    else:
        st.markdown(
            '<div class="omni-nav-note" style="margin-top:16px">Sign in to start a discussion or reply.</div>',
            unsafe_allow_html=True,
        )


def _create_form(user) -> None:
    with SessionLocal() as session:
        repos = list(session.scalars(select(Repository).where(
            Repository.is_deleted.is_(False)).order_by(Repository.title).limit(300)).all())
        visible = [repo for repo in repos if (
            (repo.visibility == "Public" and repo.publication_status == "Published")
            or repo.owner_id == user.id
            or any(collab.user_id == user.id for collab in repo.collaborators)
            or can_moderate(user)
        )]
    options = [0] + [repo.id for repo in visible]
    with st.form("new_discussion_form"):
        repository_id = st.selectbox(
            "Related repository", options,
            format_func=lambda value: "General discussion (no repository)" if value == 0
            else next(repo.title for repo in visible if repo.id == value),
        )
        title = st.text_input("Discussion title")
        body = st.text_area("Opening message or question", height=130)
        is_question = st.checkbox("This is a question with an acceptable answer")
        if st.form_submit_button("Post discussion", type="primary"):
            try:
                with session_scope() as session:
                    repo = session.get(Repository, repository_id) if repository_id else None
                    discussion = create_discussion(session, user, title=title, body=body,
                                                   repository=repo, is_question=is_question)
                    new_id = discussion.id
                st.session_state["flash_success"] = "Discussion posted."
                navigate("discussion", discussion=new_id)
            except Exception as exc:
                st.error(str(exc))


def _detail(user, discussion_id: int) -> None:
    with SessionLocal() as session:
        discussion = get_discussion(session, discussion_id)
        if discussion is None or not can_view_discussion(session, user, discussion):
            page_header("Discussion", "This discussion is not available",
                        "It may be private, removed, or the link may be incomplete.")
            if st.button("Browse discussions", type="primary"):
                navigate("discussions")
            return
        repo = discussion.repository
        comments = sorted(discussion.comments, key=lambda comment: comment.created_at)
        accepted_id = next((comment.id for comment in comments if comment.is_accepted), None)
        can_accept = bool(user and discussion.is_question and can_manage_discussion(session, user, discussion))
        can_manage_thread = bool(user and can_manage_discussion(session, user, discussion))
        can_moderate_thread = bool(user and can_moderate_discussion(session, user, discussion))
        st.markdown(
            f"""
            <div class="omni-page-head">
              <div class="omni-kicker">{'Research question' if discussion.is_question else 'Discussion'}</div>
              <div style="display:flex;flex-wrap:wrap;gap:7px;margin-bottom:8px">
                {badge(discussion.status, "success" if discussion.status == "Answered" else "warning")}
                {badge("Locked") if discussion.is_locked else ""}
              </div>
              <h1>{esc(discussion.title)}</h1>
              <p>Started by {esc(discussion.author.username if discussion.author else "Unknown")}
              · {esc(format_date(discussion.created_at, True))}
              {(' · ' + '<a href="?page=repository&repo=' + str(repo.id) + '" style="color:#F47721">' + esc(repo.title) + '</a>') if repo else ' · General network'}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(discussion.body or "")
        if discussion.is_question:
            st.caption("The asker, a repository editor or a moderator may mark one reply as the accepted "
                       "answer. An accepted answer is not automatically verified by OMNILOGY.")
        section_title("Replies", f"{len(comments)} visible contributions")
        top_level = [c for c in comments if c.parent_id is None]
        for comment in top_level:
            _comment_block(comment, discussion, user, accepted_id, can_accept, can_moderate_thread, depth=0)
        if user is None:
            st.info("Sign in to reply, report content or mark an answer.")
        elif discussion.is_locked:
            st.caption("This discussion is locked. Moderators and repository editors can unlock it.")
        else:
            with st.form(f"reply_form_{discussion.id}"):
                body = st.text_area("Your reply", height=110, key=f"reply_body_{discussion.id}")
                if st.form_submit_button("Post reply", type="primary"):
                    try:
                        with session_scope() as session:
                            db_discussion = get_discussion(session, discussion.id)
                            add_comment(session, db_discussion, user, body)
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
        if can_manage_thread:
            section_title("Moderation", "Author, repository editors and moderators")
            cols = st.columns(3)
            if cols[0].button("Lock discussion" if not discussion.is_locked else "Unlock discussion",
                             key=f"lock_discussion_{discussion.id}"):
                try:
                    new_locked = not discussion.is_locked
                    with session_scope() as session:
                        db_discussion = get_discussion(session, discussion.id)
                        set_discussion_locked(session, db_discussion, user, new_locked)
                    audit("discussion_locked" if new_locked else "discussion_unlocked",
                          user_id=user.id, entity_type="discussion", entity_id=discussion.id)
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
            status_options = ["Open", "Answered", "Closed"]
            with cols[1]:
                new_status = st.selectbox("Discussion status", status_options,
                                          index=status_options.index(discussion.status)
                                          if discussion.status in status_options else 0,
                                          key=f"disc_status_{discussion.id}")
                if st.button("Set status", key=f"disc_status_btn_{discussion.id}"):
                    try:
                        with session_scope() as session:
                            db_discussion = get_discussion(session, discussion.id)
                            set_discussion_status(session, db_discussion, user, new_status)
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
        if st.button("← Back to discussions", key="disc_back"):
            navigate("discussions")


def _comment_block(comment, discussion, user, accepted_id, can_accept, can_moderate_thread, depth: int) -> None:
    is_accepted = accepted_id == comment.id
    author = comment.author.username if comment.author else "Unknown"
    border = "2px solid #F47721" if is_accepted else "1px solid #29292D"
    st.markdown(
        f"""
        <div style="border:{border};border-radius:6px;padding:12px 14px;margin:{8 + depth * 10}px 0 8px {depth * 16}px;background:#17171A">
          <div style="font-size:.78rem;color:#A7A7AD;margin-bottom:6px">
            <b style="color:#EDEDF0">{esc(author)}</b> · {esc(format_date(comment.created_at, True))}
            {' · <span style="color:#F47721">ACCEPTED ANSWER</span>' if is_accepted else ''}
            {' · <span style="color:#E0A35E">hidden from public view</span>' if comment.is_hidden else ''}
          </div>
          <div style="font-size:.88rem;color:#E5E5E9;white-space:pre-wrap">{esc(comment.body)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if comment.is_hidden and not can_moderate_thread:
        return
    action_cols = st.columns([1, 1, 1, 3])
    if can_accept and discussion.is_question and not is_accepted and not comment.is_hidden:
        if action_cols[0].button("Accept answer", key=f"accept_{comment.id}"):
            try:
                with session_scope() as session:
                    db_comment = session.get(DiscussionComment, comment.id)
                    db_discussion = get_discussion(session, discussion.id)
                    accept_answer(session, db_discussion, db_comment, user)
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
    if user is not None:
        with action_cols[1].popover("Reply"):
            with st.form(f"reply_to_{comment.id}"):
                body = st.text_area("Reply", height=80, key=f"reply_text_{comment.id}")
                if st.form_submit_button("Post reply"):
                    try:
                        with session_scope() as session:
                            db_discussion = get_discussion(session, discussion.id)
                            add_comment(session, db_discussion, user, body, parent_id=comment.id)
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
        with action_cols[2].popover("Report"):
            with st.form(f"report_{comment.id}"):
                reason = st.selectbox("Reason", ["Harassment or abuse", "Misinformation concern",
                                                 "Privacy violation", "Spam", "Copyright concern", "Other"],
                                      key=f"report_reason_{comment.id}")
                details = st.text_area("Details", height=70, key=f"report_details_{comment.id}")
                if st.form_submit_button("Submit report"):
                    try:
                        with session_scope() as session:
                            db_comment = session.get(DiscussionComment, comment.id)
                            report_content(
                                session, user,
                                entity_type="comment",
                                entity_id=comment.id,
                                reason=f"{reason}: {details}".strip(),
                            )
                        st.success("Report sent to moderators.")
                    except Exception as exc:
                        st.error(str(exc))
    if can_moderate_thread:
        if action_cols[2].button("Hide" if not comment.is_hidden else "Restore",
                                 key=f"hide_{comment.id}"):
            try:
                with session_scope() as session:
                    db_comment = session.get(DiscussionComment, comment.id)
                    moderate_comment(session, db_comment, user, hide=not comment.is_hidden)
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
    for reply in sorted(comment.replies, key=lambda item: item.created_at):
        _comment_block(reply, discussion, user, accepted_id, can_accept, can_moderate_thread, depth + 1)
