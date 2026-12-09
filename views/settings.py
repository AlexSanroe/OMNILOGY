"""Account settings, security, administration and moderation."""
from __future__ import annotations

import streamlit as st
from sqlalchemy import select

from components.cards import badge, empty_state, esc, page_header, section_title
from config.constants import ROLES
from config.settings import settings
from core.authentication import audit, delete_account, end_session, start_session
from core.permissions import can_moderate, is_administrator
from core.storage import create_backup, list_backups
from core.utilities import format_date, human_size, utcnow
from database.connection import SessionLocal, database_health, session_scope
from database.initialization import database_status
from database.models import ContentReport, Organization, OrganizationMember, User, UserProfile
from services.collaboration_service import list_reports, resolve_report
from services.demo_service import demo_data_present, remove_demo_data, seed_demo_data
from services.researcher_service import avatar_bytes, update_password, update_profile, upload_avatar


def render(user) -> None:
    if user is None:
        st.warning("Sign in to manage account settings.")
        return
    page_header("Settings", "Account, security and administration",
                "Account, privacy and platform settings for this OMNILOGY deployment.")
    with SessionLocal() as session:
        db_user = session.get(User, user.id)
        profile = session.get(UserProfile, user.id)
        memberships = list(session.scalars(select(Organization).join(
            OrganizationMember, OrganizationMember.organization_id == Organization.id
        ).where(OrganizationMember.user_id == user.id).order_by(Organization.name)).all())
        role = db_user.role if db_user else user.role
        username = db_user.username if db_user else user.username
        email = db_user.email if db_user else ""
        email_verified = bool(db_user.email_verified) if db_user else False
        created_at = db_user.created_at if db_user else None
        last_login = db_user.last_login_at if db_user else None
        profile_values = {
            "full_name": profile.full_name if profile else "",
            "bio": profile.bio if profile else "",
            "research_interests": profile.research_interests if profile else "",
            "website": profile.website if profile else "",
            "location": profile.location if profile else "",
            "orcid": profile.orcid or "" if profile else "",
            "organization_id": profile.organization_id if profile else None,
            "avatar": avatar_bytes(profile),
        }
    tab_labels = ["Profile", "Security"]
    if is_administrator(user):
        tab_labels.append("Administration")
    if can_moderate(user):
        tab_labels.append("Moderation")
    tabs = st.tabs(tab_labels)
    with tabs[0]:
        _profile_tab(user, profile_values, memberships)
    with tabs[1]:
        _security_tab(user, username, email, email_verified, role, created_at, last_login)
    idx = 2
    if is_administrator(user):
        with tabs[idx]:
            _admin_tab(user)
        idx += 1
    if can_moderate(user):
        with tabs[idx]:
            _moderation_tab(user)


def _profile_tab(user, values, memberships) -> None:
    section_title("Public profile", "Visible on your researcher page")
    avatar_col, form_col = st.columns([1, 3], gap="large")
    with avatar_col:
        if values["avatar"]:
            import base64
            encoded = base64.b64encode(values["avatar"]).decode("ascii")
            st.markdown(
                f'<img src="data:image/png;base64,{encoded}" style="width:140px;height:140px;'
                f'border-radius:50%;object-fit:cover;border:1px solid #303035">',
                unsafe_allow_html=True,
            )
        else:
            from core.utilities import initials
            display = values["full_name"] or user.username
            st.markdown(
                f'<div class="omni-avatar" style="width:140px;height:140px;font-size:2.4rem">'
                f'{esc(initials(display))}</div>',
                unsafe_allow_html=True,
            )
        upload = st.file_uploader("Profile picture", type=["png", "jpg", "jpeg", "webp"],
                                  key="avatar_upload", help="Maximum 5 MB. Stored as a managed file.")
        if st.button("Upload picture", key="avatar_upload_btn"):
            if upload is None:
                st.error("Choose an image file.")
            else:
                try:
                    with session_scope() as session:
                        upload_avatar(session, user, upload.getvalue(), upload.name, upload.type or "")
                    st.success("Profile picture updated.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
    with form_col:
        org_options = [0] + [org.id for org in memberships]
        with st.form("profile_form"):
            c1, c2 = st.columns(2)
            full_name = c1.text_input("Display name", value=values["full_name"])
            location = c2.text_input("Location", value=values["location"])
            bio = st.text_area("Biography", value=values["bio"], height=120,
                               help="Describe your research background and current work.")
            research_interests = st.text_area("Research interests", value=values["research_interests"],
                                              height=90)
            c3, c4, c5 = st.columns(3)
            website = c3.text_input("Website", value=values["website"],
                                    placeholder="https://example.org")
            orcid = c4.text_input("ORCID", value=values["orcid"],
                                  placeholder="0000-0000-0000-0000")
            org_id = c5.selectbox(
                "Primary affiliation", org_options,
                index=org_options.index(values["organization_id"])
                if values["organization_id"] in org_options else 0,
                format_func=lambda value: "No organization" if value == 0 else next(
                    org.name for org in memberships if org.id == value),
            )
            submitted = st.form_submit_button("Save profile", type="primary")
        if submitted:
            try:
                with session_scope() as session:
                    update_profile(
                        session, user, full_name=full_name, bio=bio,
                        research_interests=research_interests, website=website,
                        location=location, orcid=orcid,
                        organization_id=org_id or None,
                    )
                st.success("Profile updated.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
        st.caption("Join an organization before selecting it as your primary affiliation.")


def _security_tab(user, username, email, email_verified, role, created_at, last_login) -> None:
    section_title("Account", "Identity and verification")
    st.markdown(
        f"""
        <div class="omni-card">
          <div class="omni-stat-label">Account details</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:10px;font-size:.84rem">
            <div><span style="color:#8F8F97">Username</span><br>{esc(username)}</div>
            <div><span style="color:#8F8F97">Role</span><br>{esc(role.replace('_', ' ').title())}</div>
            <div><span style="color:#8F8F97">Email</span><br>{esc(email)}<br>
              <span class="omni-badge">{'Verified' if email_verified else 'Not verified'}</span></div>
            <div><span style="color:#8F8F97">Created</span><br>{esc(format_date(created_at, True))}</div>
            <div><span style="color:#8F8F97">Last sign-in</span><br>{esc(format_date(last_login, True) if last_login else 'First session')}</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if not email_verified:
        st.warning("Your email address is not verified. Verify it to protect account recovery.")
        if st.button("Verify email address", key="verify_email_btn"):
            st.query_params.clear()
            st.query_params["page"] = "verify"
            st.rerun()
    section_title("Change password", "bcrypt password hashing")
    with st.form("password_form"):
        current = st.text_input("Current password", type="password")
        new = st.text_input("New password", type="password",
                            help="At least 12 characters with upper case, lower case, a number and a symbol.")
        confirmation = st.text_input("Confirm new password", type="password")
        submitted = st.form_submit_button("Change password", type="primary")
    if submitted:
        try:
            with session_scope() as session:
                update_password(session, user, current, new, confirmation)
            with SessionLocal() as session:
                fresh = session.get(User, user.id)
                session.expunge(fresh)
            start_session(fresh)
            audit("password_changed", user_id=user.id, entity_type="user", entity_id=user.id)
            st.success("Password changed. Other sessions have been signed out.")
        except Exception as exc:
            st.error(str(exc))
    st.caption("Passwords are hashed with bcrypt and are never stored, logged or displayed in plain text. "
               "Changing your password signs out every other browser session.")

    section_title("Delete account", "Permanent privacy action")
    st.caption("Deleting your account erases your profile, avatar, memberships, bookmarks and notifications. "
               "Public research records you authored remain attributable to an anonymised “Deleted contributor” "
               "so that provenance and citations are not falsified. This action cannot be undone.")
    with st.expander("Delete my account permanently"):
        with st.form("delete_account_form"):
            delete_password = st.text_input("Current password", type="password",
                                            key="delete_account_password")
            delete_confirmation = st.text_input("Type DELETE to confirm", key="delete_account_confirm")
            delete_checked = st.checkbox(
                "I understand that my account cannot be recovered and my profile data will be erased.",
                key="delete_account_checked",
            )
            if st.form_submit_button("Delete account permanently", type="primary"):
                if not delete_checked:
                    st.error("Confirm that you understand this action cannot be undone.")
                else:
                    try:
                        with session_scope() as session:
                            delete_account(session, user, delete_password, delete_confirmation)
                        audit("account_deleted", user_id=user.id, entity_type="user", entity_id=user.id,
                              details="Self-service account deletion and anonymisation.")
                        end_session()
                        st.session_state.pop("guest_view", None)
                        st.query_params.clear()
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))


def _admin_tab(user) -> None:
    section_title("Demonstration data", "Fictional examples, removable without touching real records")
    with SessionLocal() as session:
        has_demo = demo_data_present(session)
    if has_demo:
        st.info("Clearly labelled fictional demonstration research is currently loaded. It is marked DEMO "
                "throughout the interface and excluded from genuine researcher output counts.")
        st.warning("Removing demonstration data deletes the fictional demo accounts, repositories, files, "
                   "museum objects and knowledge-graph records created by the demo seed. Genuine records are "
                   "not touched.")
        with st.form("remove_demo_form"):
            confirm = st.checkbox("I understand that demonstration records and demo account files will be removed.")
            if st.form_submit_button("Remove demonstration data"):
                if not confirm:
                    st.error("Confirm the removal first.")
                else:
                    try:
                        with session_scope() as session:
                            result = remove_demo_data(session)
                        audit("demo_data_removed", user_id=user.id, entity_type="system",
                              details=str(result))
                        st.success(f"Demonstration data removed: {result['removed_repositories']} repositories, "
                                   f"{result['removed_museum_objects']} museum objects, "
                                   f"{result['removed_demo_accounts']} demo accounts.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Demonstration data could not be fully removed: {exc}")
    else:
        st.caption("No demonstration data is loaded.")
        if st.button("Load fictional demonstration research", type="primary", key="load_demo_btn"):
            try:
                with session_scope() as session:
                    result = seed_demo_data(session)
                audit("demo_data_loaded", user_id=user.id, entity_type="system", details=str(result))
                st.success(result["message"])
                st.rerun()
            except Exception as exc:
                st.error(f"Demonstration data could not be loaded: {exc}")
    section_title("Backup", "Portable database + private files archive")
    if settings.is_postgres or settings.storage_backend != "local":
        st.caption("Create a private ZIP containing a logical database dump and all managed files. "
                   "It is stored locally for download and copied to the private backup bucket when configured. "
                   "This archive contains personal data; keep it private.")
    else:
        st.caption("Create a portable ZIP containing a consistent SQLite copy and managed files. "
                   "Backups are written to data/backups and never leave this computer automatically.")
    if st.button("Create backup now", type="primary", key="create_backup_btn"):
        try:
            path = create_backup()
            audit("backup_created", user_id=user.id, entity_type="system", details=path.name)
            st.session_state["backup_ready"] = str(path)
            st.success(f"Backup created: {path.name} ({human_size(path.stat().st_size)}).")
        except Exception as exc:
            st.error(f"Backup failed: {exc}")
    backup_path = st.session_state.get("backup_ready")
    if backup_path:
        from pathlib import Path
        path = Path(backup_path)
        if path.exists():
            st.download_button("↓ Download latest backup", data=path.read_bytes(),
                               file_name=path.name, mime="application/zip",
                               key="backup_download")
    backups = list_backups()
    if backups:
        import datetime as _dt
        st.dataframe(
            [{"File": path.name, "Size": human_size(path.stat().st_size),
              "Created": format_date(_dt.datetime.fromtimestamp(path.stat().st_mtime), True)}
             for path in backups[-8:]],
            use_container_width=True, hide_index=True,
        )

    section_title("System health", "Database, storage and configuration")
    health = database_health()
    status = database_status()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Database", "Online" if health["ok"] else "Unavailable", f"{health['latency_ms']} ms")
    c2.metric("Engine", health["dialect"], f"schema v{status['schema_version']}")
    c3.metric("Tables", status["table_count"], "managed schema")
    try:
        from core.storage_backends import storage_health
        storage_ok, storage_note = storage_health()
    except Exception:
        storage_ok, storage_note = False, "check failed"
    c4.metric("Object storage", "Online" if storage_ok else "Unavailable", storage_note)
    try:
        from core.storage_backends import storage_usage
        usage = storage_usage()
    except Exception:
        usage = None
    if usage is not None:
        st.caption(
            f"Object storage capacity: {human_size(usage.used_bytes)} of "
            f"{human_size(usage.quota_bytes)} used ({usage.percent:.1f}%), including "
            f"{human_size(usage.backup_bytes)} of private backups. "
            f"Uploads are refused above {settings.storage_quota_mb} MB; existing research is never "
            "deleted and billing is never upgraded automatically."
        )
        if usage.percent >= 100:
            st.error(
                "The application storage ceiling is full. New uploads and replacements will be "
                "refused until an administrator removes disposable backups or raises the ceiling."
            )
        elif usage.percent >= settings.storage_warning_percent:
            st.warning(
                f"Object storage is at {usage.percent:.1f}% of the "
                f"{settings.storage_quota_mb} MB application ceiling, including the private "
                "backup bucket. Plan retention before new uploads are refused."
            )
    elif settings.storage_backend == "s3":
        st.warning(
            "Object storage capacity could not be measured. New uploads will be refused until "
            "the S3 endpoint, credentials and bucket permissions are working."
        )
    st.caption(f"Environment: {settings.environment} · Storage backend: {settings.storage_backend} · "
               f"Email transport: {settings.email_transport} · Upload limit: {settings.max_upload_mb} MB · "
               f"Storage ceiling: {settings.storage_quota_mb} MB")
    for issue in (settings.production_issues() if settings.is_production else []):
        st.warning(issue)

    section_title("User administration", "Roles and account status")
    with SessionLocal() as session:
        users = list(session.scalars(select(User).order_by(User.username)).all())
    for account in users:
        cols = st.columns([2.5, 1.3, 1.2, 1, 1.1])
        cols[0].markdown(f"**{esc(account.username)}**  \n{esc(account.email)}")
        cols[1].caption(f"Joined {format_date(account.created_at)}")
        if account.id == user.id:
            cols[2].markdown(badge("Current account", "accent"), unsafe_allow_html=True)
            continue
        with cols[2]:
            new_role = st.selectbox("Role", ROLES, index=ROLES.index(account.role) if account.role in ROLES else 1,
                                    key=f"role_{account.id}", label_visibility="collapsed")
        if cols[3].button("Save", key=f"role_save_{account.id}"):
            try:
                with session_scope() as session:
                    db_account = session.get(User, account.id)
                    db_account.role = new_role
                    db_account.updated_at = utcnow()
                audit("user_role_changed", user_id=user.id, entity_type="user", entity_id=account.id,
                      details=f"Role set to {new_role}")
                st.success(f"Role updated for {account.username}.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
        if cols[4].button("Deactivate" if account.is_active else "Reactivate",
                          key=f"active_{account.id}"):
            try:
                with session_scope() as session:
                    db_account = session.get(User, account.id)
                    db_account.is_active = not account.is_active
                    db_account.updated_at = utcnow()
                audit("user_status_changed", user_id=user.id, entity_type="user", entity_id=account.id,
                      details="Activated" if not account.is_active else "Deactivated")
                st.success("Account status updated.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
    st.caption("Deactivating an account blocks sign-in without erasing research records. Users can delete their "
               "own account from Settings → Security; deletion anonymises the profile while preserving provenance.")


def _moderation_tab(user) -> None:
    section_title("Content reports", "Open reports from the community")
    with SessionLocal() as session:
        reports = list_reports(session, status="Open")
    if not reports:
        empty_state("No open reports", "There are no unresolved content reports.", "◇")
        return
    for report in reports:
        with st.expander(f"{report.entity_type.title()} #{report.entity_id} · {report.reason} · "
                         f"{format_date(report.created_at, True)}"):
            st.markdown(f"**Reported by:** {esc(report.reporter.username if report.reporter else 'Unknown')}")
            st.markdown(f"**Reason:** {esc(report.reason)}")
            c1, c2 = st.columns(2)
            if c1.button("Mark resolved", key=f"resolve_{report.id}"):
                try:
                    with session_scope() as session:
                        db_report = session.get(ContentReport, report.id)
                        resolve_report(session, db_report, user, "Resolved")
                    st.success("Report resolved.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
            if c2.button("Dismiss", key=f"dismiss_{report.id}"):
                try:
                    with session_scope() as session:
                        db_report = session.get(ContentReport, report.id)
                        resolve_report(session, db_report, user, "Dismissed")
                    st.success("Report dismissed.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
