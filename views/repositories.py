"""Research repository discovery, creation and integrated detail workspace."""
from __future__ import annotations

from urllib.parse import quote

import streamlit as st
from sqlalchemy import func, select

from components.cards import (
    badge,
    demo_notice,
    empty_state,
    esc,
    page_header,
    repository_card,
    section_title,
)
from components.sidebar import navigate
from config.constants import (
    CONTRIBUTION_TYPES,
    DOMAINS,
    DOMAIN_SUBCATEGORIES,
    LICENSES,
    LOCATION_TYPES,
    REPOSITORY_VISIBILITIES,
    REVIEW_STATUSES,
)
from config.settings import settings
from core.permissions import (
    can_delete_repository,
    can_edit_repository,
    can_manage_collaborators,
    can_view_repository,
)
from core.utilities import format_date, human_size, owner_label_for_repository, truncate
from core.validation import ValidationError
from database.connection import SessionLocal, session_scope
from database.models import (
    Fork,
    ContributionProposal,
    MuseumObject,
    Organization,
    OrganizationMember,
    Repository,
    ResearchContribution,
    ResearchDocument,
    Revision,
    User,
)
from services.classification_service import classify_repository, classify_text
from services.collaboration_service import (
    create_discussion,
    create_proposal,
    list_discussions,
    list_proposals,
    review_proposal,
)
from services.contribution_service import create_contribution, list_contributions, update_contribution
from services.document_service import (
    get_document,
    list_documents,
    read_document,
    render_preview,
    replace_document,
    retire_document,
    upload_document,
    verify_file_integrity,
)
from services.repository_service import (
    add_collaborator,
    add_research_location,
    create_repository,
    delete_repository,
    delete_research_location,
    find_user,
    fork_repository,
    get_repository,
    list_repositories,
    remove_collaborator,
    set_publication_status,
    set_visibility,
    toggle_bookmark,
    update_repository,
    user_repositories,
)
from services.revision_service import diff_metadata, list_revisions, restore_metadata
from services.search_service import similar_research


def _flash() -> None:
    if message := st.session_state.pop("flash_success", None):
        st.success(message)
    if message := st.session_state.pop("flash_warning", None):
        st.warning(message)
    if message := st.session_state.pop("flash_error", None):
        st.error(message)


def _query_int(name: str) -> int | None:
    value = st.query_params.get(name)
    if isinstance(value, list):
        value = value[0] if value else None
    try:
        return int(value) if value else None
    except (TypeError, ValueError):
        return None


def render(user) -> None:
    _flash()
    repository_id = _query_int("repo")
    if repository_id:
        _render_detail(user, repository_id)
    else:
        _render_list(user)


# ---------------------------------------------------------------------------
# Discovery and creation
# ---------------------------------------------------------------------------

def _render_list(user) -> None:
    page_header("Research repositories", "Organize evidence, documents and revision history",
                "Repositories are research workspaces for a domain, a line of inquiry or a collection of evidence. "
                "Every published record states whether it has been reviewed.")
    discover_tab = st.container()
    my_tab = None
    if user is not None:
        tabs = st.tabs(["Discover public research", "My repositories"])
        discover_tab, my_tab = tabs[0], tabs[1]
    with discover_tab:
        filter_cols = st.columns([2.3, 1.2, 1.2, 1.1])
        with filter_cols[0]:
            search = st.text_input("Search repositories", placeholder="Title or description", key="repo_search")
        with filter_cols[1]:
            domain = st.selectbox("Domain", ["All domains"] + DOMAINS, key="repo_domain")
        with filter_cols[2]:
            tag_filter = st.text_input("Tag", placeholder="e.g. stratigraphy", key="repo_tag")
        with filter_cols[3]:
            st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
            if st.button("Search", type="primary", use_container_width=True, key="repo_filter_btn"):
                st.rerun()
        page_num = max(int(st.session_state.get("repo_page", 1)), 1)
        with SessionLocal() as session:
            repos, total = list_repositories(
                session, search=search, domain=None if domain == "All domains" else domain,
                tag=tag_filter.strip() or None, page=page_num, per_page=settings.page_size,
            )
        st.caption(f"{total:,} published public repositories · page {page_num}")
        if repos:
            columns = st.columns(3)
            for idx, repo in enumerate(repos):
                with columns[idx % 3]:
                    repository_card(repo)
                    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
            if total > settings.page_size:
                nav_cols = st.columns([1, 1, 4])
                with nav_cols[0]:
                    if st.button("← Previous", disabled=page_num <= 1, key="repo_prev"):
                        st.session_state["repo_page"] = page_num - 1
                        st.rerun()
                with nav_cols[1]:
                    if st.button("Next →", disabled=page_num * settings.page_size >= total, key="repo_next"):
                        st.session_state["repo_page"] = page_num + 1
                        st.rerun()
        else:
            empty_state("No repositories match these filters",
                        "Try a broader search or remove a filter. Public discovery never includes private or draft records.",
                        "⌕")
        with st.expander("Need help choosing a research domain?"):
            st.caption("Paste a title, abstract or field-note excerpt. This local tool uses transparent keyword evidence; "
                       "review the suggestion and correct it if wrong.")
            analysis_text = st.text_area("Text to analyze", key="create_domain_text", height=100)
            if st.button("Suggest a domain", key="create_domain_btn"):
                result = classify_text(analysis_text)
                st.session_state["create_domain_result"] = {
                    "domain": result.suggested_domain, "confidence": result.confidence,
                    "terms": result.supporting_terms, "alternatives": result.alternatives,
                    "note": result.note,
                }
            result = st.session_state.get("create_domain_result")
            if result:
                if result["domain"]:
                    st.info(f"Suggested domain: **{result['domain']}** · heuristic relevance "
                            f"{result['confidence']:.0%} · supporting terms: {', '.join(result['terms'][:6])}")
                    st.caption(result["note"])
                else:
                    st.warning(result["note"])
    if my_tab is not None:
        with my_tab:
            create_open = st.query_params.get("create") == "1"
            with st.expander("Create a research repository", expanded=create_open):
                _create_form(user)
            with SessionLocal() as session:
                mine = user_repositories(session, user)
            if mine:
                st.caption("Private, draft and archived records are visible here only to you and collaborators.")
                cols = st.columns(3)
                for idx, repo in enumerate(mine):
                    with cols[idx % 3]:
                        repository_card(repo, show_visibility=True)
                        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
            else:
                empty_state("Your research workspace is empty",
                            "Create a repository to establish a durable, versioned research record.", "◈")
    if user is None:
        st.markdown(
            '<div class="omni-nav-note" style="margin-top:18px">Want to publish research? '
            '<a href="?page=dashboard">Return to sign in</a> or create a free local account.</div>',
            unsafe_allow_html=True,
        )


def _create_form(user) -> None:
    with st.form("create_repository_form"):
        title = st.text_input("Repository title", placeholder="A clear, specific research title")
        description = st.text_area("Description", height=130,
                                   placeholder="Scope, research question, methods and what evidence the repository will contain.")
        c1, c2 = st.columns(2)
        with c1:
            domain = st.selectbox("Research domain", DOMAINS)
            subcategory = st.selectbox("Subcategory", ["Choose later"] + DOMAIN_SUBCATEGORIES[domain])
            visibility = st.radio("Visibility", REPOSITORY_VISIBILITIES, horizontal=True,
                                  help="Private records are never included in public search.")
        with c2:
            tags_raw = st.text_input("Tags", placeholder="comma-separated, up to 25")
            license_choice = st.selectbox("Rights / license", LICENSES)
            publish = st.checkbox("Publish to public discovery now", help="Public visibility is required.")
        with st.expander("Location and organization (optional)"):
            loc1, loc2, loc3 = st.columns([2, 1, 1])
            location_name = loc1.text_input("Place name")
            latitude = loc2.number_input("Latitude", min_value=-90.0, max_value=90.0, value=None, format="%.5f")
            longitude = loc3.number_input("Longitude", min_value=-180.0, max_value=180.0, value=None, format="%.5f")
            org_options = _user_organizations(user)
            org_id = st.selectbox("Organization affiliation", [0] + [org.id for org in org_options],
                                  format_func=lambda value: "No organization" if value == 0 else next(
                                      org.name for org in org_options if org.id == value))
        submitted = st.form_submit_button("Create repository", type="primary")
    if submitted:
        try:
            with session_scope() as session:
                repo = create_repository(
                    session, user, title=title, description=description, domain=domain,
                    subcategory="" if subcategory == "Choose later" else subcategory,
                    visibility=visibility, tags=[] if not tags_raw.strip() else tags_raw.split(","),
                    license=license_choice, location_name=location_name,
                    latitude=latitude if latitude not in (0, None) or longitude is not None else None,
                    longitude=longitude,
                    organization_id=org_id or None,
                    publication_status="Published" if publish else "Draft",
                )
                repo_id = repo.id
            st.session_state["flash_success"] = "Repository created. Add evidence, documents and collaborators."
            navigate("repository", repo=repo_id)
        except (ValidationError, PermissionError) as exc:
            st.error(str(exc))
        except Exception:
            from core.logging_config import logger
            logger.exception("Repository creation failed")
            st.error("The repository could not be created. Check the local log for diagnostic information.")


def _user_organizations(user) -> list[Organization]:
    if not user:
        return []
    with SessionLocal() as session:
        return list(session.scalars(select(Organization).join(
            OrganizationMember, OrganizationMember.organization_id == Organization.id
        ).where(OrganizationMember.user_id == user.id).order_by(Organization.name)).all())


# ---------------------------------------------------------------------------
# Repository detail
# ---------------------------------------------------------------------------

def _render_detail(user, repository_id: int) -> None:
    with SessionLocal() as session:
        repo = get_repository(session, repository_id=repository_id)
        if repo is None:
            page_header("Repository", "Repository not found", "It may have been removed or the link is incomplete.")
            if st.button("Browse public repositories", type="primary"):
                navigate("repositories")
            return
        if not can_view_repository(session, user, repo):
            page_header("Restricted research", "This repository is not available",
                        "Private and draft research is visible only to its owner, collaborators and administrators.")
            if st.button("Return to discovery", type="primary"):
                navigate("repositories")
            return
        is_editor = can_edit_repository(session, user, repo)
        can_manage = can_manage_collaborators(session, user, repo)
        is_owner = bool(user and repo.owner_id == user.id)
        bookmarked = False
        if user:
            from database.models import Bookmark
            bookmarked = bool(session.scalar(select(Bookmark.id).where(
                Bookmark.user_id == user.id, Bookmark.repository_id == repo.id)))
        doc_count = int(session.scalar(select(func.count()).select_from(ResearchDocument).where(
            ResearchDocument.repository_id == repo.id,
            ResearchDocument.is_current.is_(True))) or 0)
        contribution_count = int(session.scalar(select(func.count()).select_from(ResearchContribution).where(
            ResearchContribution.repository_id == repo.id)) or 0)
        discussion_count = len(list_discussions(session, repository_id=repo.id, limit=100))
        proposal_count = len(list_proposals(session, repo))
        revisions_count = int(session.scalar(select(func.count()).select_from(Revision).where(
            Revision.repository_id == repo.id)) or 0)
        fork_rows = session.execute(
            select(Fork, User, Repository)
            .join(User, User.id == Fork.forked_by)
            .join(Repository, Repository.id == Fork.forked_repository_id)
            .where(Fork.original_repository_id == repo.id)
        ).all()
        fork_info_row = session.execute(
            select(Fork, User).join(User, User.id == Fork.forked_by)
            .where(Fork.forked_repository_id == repo.id)
        ).first()
        fork_info = fork_info_row
        owner_name = owner_label_for_repository(repo)
        owner_link = f'?page=researcher&username={quote(repo.owner.username)}' if repo.owner else "#"
    st.markdown(
        f"""
        <div class="omni-page-head">
          <div class="omni-kicker">Research repository · {esc(repo.domain)}</div>
          <div style="display:flex;flex-wrap:wrap;gap:7px;margin-bottom:8px">
            {badge(repo.domain, "accent")}{badge(repo.publication_status, "success" if repo.publication_status == "Published" else "warning")}
            {badge(repo.visibility)}{badge("DEMO", "demo") if repo.is_demo else ""}
          </div>
          <h1>{esc(repo.title)}</h1>
          <p><a href="{owner_link}" style="color:#F47721">{esc(owner_name)}</a>
          {(' · ' + esc(repo.organization.name)) if repo.organization else ''} · Updated {format_date(repo.updated_at)}
          {' · Forked from ' + esc(repo.fork_of.title) if repo.fork_of else ''}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if repo.is_demo:
        demo_notice("This repository is fictional demonstration research. It is not a real discovery and must not be cited.")
    record_cols = st.columns([1, 1, 1, 1, 2.5])
    with record_cols[0]:
        st.markdown(f'<div class="omni-meta">◇ {contribution_count} contributions</div>', unsafe_allow_html=True)
    with record_cols[1]:
        st.markdown(f'<div class="omni-meta">▤ {doc_count} documents</div>', unsafe_allow_html=True)
    with record_cols[2]:
        st.markdown(f'<div class="omni-meta">◌ {discussion_count} discussions</div>', unsafe_allow_html=True)
    with record_cols[3]:
        st.markdown(f'<div class="omni-meta">↻ {revisions_count} revisions</div>', unsafe_allow_html=True)
    with record_cols[4]:
        action_cols = st.columns([1.2, 1.1, 1.1])
        with action_cols[0]:
            if user:
                if st.button("★ Saved" if bookmarked else "☆ Save", key="repo_bookmark", use_container_width=True):
                    with session_scope() as session:
                        toggle_bookmark(session, user, repo.id)
                    st.rerun()
        with action_cols[1]:
            if st.button("Explore", key="repo_back", use_container_width=True):
                navigate("repositories")
        with action_cols[2]:
            if user and not is_editor:
                if st.button("Propose", key="repo_propose_top", use_container_width=True):
                    st.session_state["repo_tab_target"] = "Proposals"
                    st.rerun()

    tab_labels = ["Overview", f"Contributions ({contribution_count})", f"Documents ({doc_count})",
                  "Discussions", f"Proposals ({proposal_count})",
                  f"Version history ({revisions_count})", "Locations"]
    if is_editor:
        tab_labels.append("Repository settings")
    tabs = st.tabs(tab_labels)
    tab_index = 0
    with tabs[tab_index]:
        _tab_overview(user, repo, is_editor)
    tab_index += 1
    with tabs[tab_index]:
        _tab_contributions(user, repo, is_editor)
    tab_index += 1
    with tabs[tab_index]:
        _tab_documents(user, repo, is_editor)
    tab_index += 1
    with tabs[tab_index]:
        _tab_discussions(user, repo)
    tab_index += 1
    with tabs[tab_index]:
        _tab_proposals(user, repo, is_editor)
    tab_index += 1
    with tabs[tab_index]:
        _tab_history(user, repo, is_editor, fork_info, fork_rows)
    tab_index += 1
    with tabs[tab_index]:
        _tab_locations(user, repo, is_editor)
    tab_index += 1
    if is_editor:
        with tabs[tab_index]:
            _tab_settings(user, repo, is_editor, can_manage, is_owner)


def _tab_overview(user, repo, is_editor: bool) -> None:
    left, right = st.columns([1.55, 1], gap="large")
    with left:
        st.markdown('<div class="omni-kicker">Research overview</div>', unsafe_allow_html=True)
        st.markdown(repo.description or "_No description has been provided._")
        st.markdown(
            f"""
            <div class="omni-card" style="margin-top:16px">
              <div class="omni-stat-label">Record context</div>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:10px;font-size:.82rem">
                <div><span style="color:#8F8F97">Domain</span><br>{esc(repo.domain)}</div>
                <div><span style="color:#8F8F97">Subcategory</span><br>{esc(repo.subcategory or 'Not specified')}</div>
                <div><span style="color:#8F8F97">License</span><br>{esc(repo.license)}</div>
                <div><span style="color:#8F8F97">Language</span><br>{esc(repo.language)}</div>
                <div><span style="color:#8F8F97">Created</span><br>{esc(format_date(repo.created_at))}</div>
                <div><span style="color:#8F8F97">Published</span><br>{esc(format_date(repo.published_at))}</div>
                <div><span style="color:#8F8F97">Location</span><br>{esc(repo.location_name or 'Not specified')}</div>
                <div><span style="color:#8F8F97">Revision history</span><br>Preserved with metadata</div>
              </div>
            </div>
            """, unsafe_allow_html=True,
        )
        if repo.tags:
            st.markdown("**Tags**")
            st.markdown(" ".join(badge(tag.name) for tag in repo.tags), unsafe_allow_html=True)
        st.markdown(
            '<div class="omni-nav-note" style="margin-top:16px">Contributions labelled '
            '<b style="color:#D9D9DE">Unverified</b> are user submissions, not established scientific facts. '
            'Review status is shown on every contribution. Always consult the underlying evidence.</div>',
            unsafe_allow_html=True,
        )
        section_title("Contributors & collaborators")
        contributors = []
        contributors.append((repo.owner, "Owner"))
        for collab in repo.collaborators:
            contributors.append((collab.user, collab.role))
        if contributors:
            for person, role in contributors:
                profile = person.profile if person else None
                display = profile.full_name if profile and profile.full_name else (person.username if person else "Unknown")
                st.markdown(
                    f'<div style="border-bottom:1px solid #29292D;padding:8px 0;font-size:.83rem">'
                    f'<a href="?page=researcher&username={quote(person.username)}" style="color:#EDEDF0;font-weight:600">{esc(display)}</a>'
                    f'<span class="omni-badge" style="margin-left:8px">{esc(role)}</span></div>',
                    unsafe_allow_html=True,
                )
        else:
            st.caption("No contributors listed.")
        section_title("Similar public research", "Lexical similarity only")
        with SessionLocal() as session:
            similar = similar_research(session, repo, limit=4) if repo.visibility == "Public" and repo.publication_status == "Published" else []
        if similar:
            st.caption("These are TF-IDF lexical similarity suggestions, not evidence of scientific agreement.")
            for hit in similar:
                st.markdown(
                    f"""
                    <div class="omni-card" style="margin-bottom:9px;padding:13px">
                      <a href="?page=repository&repo={hit.repository.id}" style="color:white;text-decoration:none">
                        <div class="omni-card-title" style="font-size:.88rem">{esc(truncate(hit.repository.title, 76))}</div>
                      </a>
                      <div class="omni-meta"><span class="omni-score">{hit.score:.0%} lexical similarity</span>
                      <span>{esc(hit.repository.domain)}</span></div>
                    </div>
                    """, unsafe_allow_html=True)
        else:
            st.caption("Not enough published public text to calculate similar research yet.")
    with right:
        st.markdown('<div class="omni-kicker">Automated domain analysis</div>', unsafe_allow_html=True)
        with SessionLocal() as session:
            result = classify_repository(session, repo)
        if result.suggested_domain:
            st.markdown(
                f"""
                <div class="omni-card">
                  <div class="omni-badge accent">Heuristic suggestion</div>
                  <div class="omni-card-title" style="margin-top:10px">{result.suggested_domain}</div>
                  <div class="omni-card-text">Relevance score: <span class="omni-score">{result.confidence:.0%}</span></div>
                  <div class="omni-card-text" style="margin-top:8px">Supporting terms: {", ".join(result.supporting_terms[:8])}</div>
                </div>
                """, unsafe_allow_html=True)
            if result.alternatives:
                st.caption("Other evidence: " + " · ".join(f"{name} {score:.0%}" for name, score in result.alternatives))
            st.caption(result.note)
            if is_editor and result.suggested_domain != repo.domain:
                if st.button(f"Use “{result.suggested_domain}” as the domain", key="apply_domain_suggestion"):
                    try:
                        with session_scope() as session:
                            db_repo = get_repository(session, repository_id=repo.id)
                            update_repository(session, db_repo, user, changes={"domain": result.suggested_domain},
                                              change_description="Domain corrected from classification suggestion")
                        st.session_state["flash_success"] = "Domain updated and a new revision was recorded."
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
        else:
            st.info(result.note)
        section_title("Related museum records")
        with SessionLocal() as session:
            objects = list(session.scalars(select(MuseumObject).where(
                MuseumObject.related_repository_id == repo.id).limit(5)).all())
        if objects:
            for obj in objects:
                st.markdown(
                    f'<div style="padding:7px 0;border-bottom:1px solid #29292D">'
                    f'<a href="?page=museum&object={obj.id}" style="color:#EDEDF0">{esc(truncate(obj.title, 60))}</a>'
                    f'<div class="omni-meta">{esc(obj.object_category)}</div></div>', unsafe_allow_html=True)
        else:
            st.caption("No museum records are linked to this repository.")


def _tab_contributions(user, repo, is_editor: bool) -> None:
    with SessionLocal() as session:
        contributions = list_contributions(session, repo, include_private=is_editor)
    if contributions:
        for item in contributions:
            with st.expander(f"{item.contribution_type} · {item.title}", expanded=False):
                st.markdown(
                    f'{badge(item.review_status, "success" if item.review_status in {"Editor Verified", "Community Reviewed"} else "warning")} '
                    f'{badge(item.visibility)} {badge("DEMO", "demo") if item.is_demo else ""}',
                    unsafe_allow_html=True,
                )
                st.markdown(item.description or "_No description._")
                cols = st.columns(3)
                cols[0].caption(f"Contributor: {item.contributor.username if item.contributor else 'Unknown'}")
                cols[1].caption(f"Date / period: {item.research_date or 'Not specified'}")
                cols[2].caption(f"Rights: {item.rights_license}")
                if item.sources:
                    st.markdown("**Sources & references**")
                    st.write(item.sources)
                if item.provenance:
                    st.markdown("**Provenance**")
                    st.write(item.provenance)
                if item.tags:
                    st.markdown(" ".join(badge(tag.name) for tag in item.tags), unsafe_allow_html=True)
                if is_editor:
                    status_form_cols = st.columns([2, 1.2])
                    new_status = status_form_cols[0].selectbox(
                        "Review status", REVIEW_STATUSES,
                        index=REVIEW_STATUSES.index(item.review_status) if item.review_status in REVIEW_STATUSES else 0,
                        key=f"contrib_status_{item.id}",
                    )
                    if status_form_cols[1].button("Update review status", key=f"contrib_status_btn_{item.id}",
                                                   use_container_width=True):
                        try:
                            with session_scope() as session:
                                db_item = session.get(ResearchContribution, item.id)
                                update_contribution(session, db_item, user, changes={"review_status": new_status})
                            st.success("Review status updated with a new revision.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))
    else:
        empty_state("No contribution records yet",
                    "Add structured evidence records here, then attach documents with provenance.", "✦")
    if is_editor:
        with st.expander("＋ Add a contribution record", expanded=not contributions):
            with st.form(f"add_contribution_{repo.id}"):
                title = st.text_input("Contribution title")
                c1, c2 = st.columns(2)
                with c1:
                    ctype = st.selectbox("Contribution type", CONTRIBUTION_TYPES)
                    category = st.selectbox("Research category", [repo.domain] + DOMAIN_SUBCATEGORIES.get(repo.domain, []))
                with c2:
                    research_date = st.text_input("Date or period", placeholder="e.g. field season, year, period")
                    rights = st.selectbox("Rights / license", LICENSES, key="contrib_rights")
                description = st.text_area("Description", height=100)
                c3, c4 = st.columns(2)
                sources = c3.text_area("Sources & references", height=90)
                provenance = c4.text_area("Provenance", height=90)
                tags_raw = st.text_input("Tags", placeholder="comma-separated", key=f"contrib_tags_{repo.id}")
                visibility = st.radio("Contribution visibility", ["Public", "Private"], horizontal=True,
                                      key=f"contrib_vis_{repo.id}")
                submitted = st.form_submit_button("Add contribution", type="primary")
            if submitted:
                try:
                    with session_scope() as session:
                        db_repo = get_repository(session, repository_id=repo.id)
                        create_contribution(
                            session, db_repo, user, title=title, contribution_type=ctype,
                            category=category, description=description, research_date=research_date,
                            sources=sources, provenance=provenance, rights_license=rights,
                            visibility=visibility, tags=tags_raw.split(",") if tags_raw.strip() else [],
                        )
                    st.success("Contribution added and preserved in the revision history.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
    else:
        st.caption("Only repository editors can add contribution records. Signed-in researchers can propose evidence instead.")


def _tab_documents(user, repo, is_editor: bool) -> None:
    show_retired = False
    if is_editor:
        show_retired = st.toggle("Show retired file versions", key=f"show_retired_{repo.id}")
    with SessionLocal() as session:
        documents = list_documents(session, repo.id, include_retired=show_retired, include_text=True)
    if documents:
        st.caption("Extracted text is searchable. Original files are preserved in managed local storage and are never executed.")
        for doc in documents:
            edits = " · retired" if not doc.is_current else ""
            with st.expander(f"{doc.original_filename} · {human_size(doc.size_bytes)}{edits}"):
                meta_cols = st.columns(4)
                meta_cols[0].caption(f"Type: {doc.extension.upper()}")
                meta_cols[1].caption(f"Uploaded: {format_date(doc.created_at)}")
                meta_cols[2].caption(f"Version: {doc.version_number}")
                meta_cols[3].caption(f"SHA-256: {doc.sha256[:10]}…")
                if doc.description:
                    st.caption(doc.description)
                if doc.extraction:
                    st.markdown(
                        f'{badge(doc.extraction.status, "success" if doc.extraction.status == "complete" else "warning")} '
                        f'{doc.extraction.char_count:,} characters extracted'
                        + (f' · {doc.extraction.page_count} pages' if doc.extraction.page_count else ''),
                        unsafe_allow_html=True,
                    )
                    if doc.extraction.error_message:
                        st.info(doc.extraction.error_message)
                if doc.is_current and (is_editor or (
                        repo.visibility == "Public" and repo.publication_status == "Published")):
                    preview_toggle = st.checkbox("Load first-page/image preview", key=f"preview_toggle_{doc.id}")
                    if preview_toggle:
                        preview_bytes, preview_kind = render_preview(doc)
                        if preview_bytes:
                            st.image(preview_bytes, caption=f"Preview of {doc.original_filename}", use_container_width=True)
                        else:
                            st.info("A visual preview is not available for this file type. The extracted text may still be searchable.")
                if doc.extraction and doc.extraction.text:
                    with st.expander("View extracted text"):
                        st.text_area("Extracted text (read only)", value=doc.extraction.text[:12000],
                                     height=180, disabled=True, key=f"extracted_{doc.id}")
                try:
                    if is_editor or (repo.visibility == "Public" and repo.publication_status == "Published"):
                        data = read_document(doc)
                        st.download_button(
                            "↓ Download original file", data=data, file_name=doc.original_filename,
                            mime=doc.mime_type, key=f"download_{doc.id}", use_container_width=False,
                        )
                except (FileNotFoundError, ValidationError) as exc:
                    st.warning(str(exc))
                if is_editor:
                    if st.button("Verify stored file hash", key=f"verify_hash_{doc.id}"):
                        st.info("Stored SHA-256 matches the recorded hash." if verify_file_integrity(doc)
                                else "Hash mismatch: the stored file may have changed outside OMNILOGY.")
                    if doc.is_current:
                        with st.expander("Replace this file"):
                            replacement = st.file_uploader(
                                "Replacement file", key=f"replace_file_{doc.id}",
                                type=["pdf", "docx", "txt", "csv", "md", "png", "jpg", "jpeg", "gif", "webp", "mp4", "glb", "gltf", "geojson"],
                            )
                            change_note = st.text_input("Change description", key=f"replace_note_{doc.id}",
                                                        value=f"Replaced {doc.original_filename}")
                            if st.button("Upload replacement", key=f"replace_btn_{doc.id}", type="primary"):
                                if replacement is None:
                                    st.error("Choose a replacement file.")
                                else:
                                    try:
                                        with session_scope() as session:
                                            db_doc = get_document(session, doc.id)
                                            replace_document(session, db_doc, user, replacement.getvalue(),
                                                             filename=replacement.name, mime_type=replacement.type,
                                                             change_description=change_note)
                                        st.success("Replacement stored. The previous file remains in history and is retired.")
                                        st.rerun()
                                    except Exception as exc:
                                        st.error(str(exc))
                        if st.checkbox("Confirm retirement of this current file", key=f"retire_confirm_{doc.id}"):
                            if st.button("Retire file", key=f"retire_btn_{doc.id}"):
                                try:
                                    with session_scope() as session:
                                        db_doc = get_document(session, doc.id)
                                        retire_document(session, db_doc, user)
                                    st.success("File retired; the original remains preserved.")
                                    st.rerun()
                                except Exception as exc:
                                    st.error(str(exc))
    else:
        empty_state("No supporting documents yet",
                    "Upload PDF, DOCX, TXT, CSV, images, maps, video or lightweight 3D files. "
                    "Text-bearing formats are indexed for search.", "▤")
    if is_editor:
        with st.expander("＋ Upload supporting documents", expanded=not documents):
            with st.form(f"upload_docs_{repo.id}"):
                uploads = st.file_uploader(
                    "Research files", accept_multiple_files=True,
                    type=["pdf", "docx", "txt", "csv", "md", "png", "jpg", "jpeg", "gif", "webp", "tif", "tiff",
                          "mp4", "webm", "glb", "gltf", "geojson"],
                    help=f"Up to {settings.max_files_per_upload} files per upload, {settings.max_upload_mb} MB each.",
                )
                descriptions = st.text_input("Short description (applied to each file)")
                with SessionLocal() as session:
                    contribs = list_contributions(session, repo, include_private=True)
                contrib_options = [0] + [c.id for c in contribs]
                linked_contrib = st.selectbox(
                    "Link to contribution record (optional)", contrib_options,
                    format_func=lambda value: "No linked contribution" if value == 0 else next(
                        c.title for c in contribs if c.id == value),
                )
                submitted = st.form_submit_button("Upload and extract text", type="primary")
            if submitted:
                if not uploads:
                    st.error("Choose at least one file.")
                elif len(uploads) > settings.max_files_per_upload:
                    st.error(f"Upload at most {settings.max_files_per_upload} files at a time.")
                else:
                    successes, failures = [], []
                    for upload in uploads:
                        if upload.size > settings.max_upload_mb * 1024 * 1024:
                            failures.append(f"{upload.name}: exceeds {settings.max_upload_mb} MB")
                            continue
                        try:
                            with session_scope() as session:
                                db_repo = get_repository(session, repository_id=repo.id)
                                upload_document(
                                    session, db_repo, user, upload.getvalue(), filename=upload.name,
                                    mime_type=upload.type or "", description=descriptions,
                                    contribution_id=linked_contrib or None,
                                )
                            successes.append(upload.name)
                        except Exception as exc:
                            failures.append(f"{upload.name}: {exc}")
                    if successes:
                        st.success(f"Uploaded and processed: {', '.join(successes)}")
                    if failures:
                        st.error("Some files were not stored: " + " | ".join(failures))
                    if successes:
                        st.rerun()
    else:
        st.caption("Only repository editors can upload or replace files.")


def _tab_discussions(user, repo) -> None:
    with SessionLocal() as session:
        discussions = list_discussions(session, repository_id=repo.id, limit=50)
    if discussions:
        for discussion in discussions:
            comments = len(discussion.comments)
            st.markdown(
                f"""
                <div class="omni-card" style="margin-bottom:9px;padding:14px 16px">
                  <div>{badge("Question" if discussion.is_question else "Discussion", "accent")}
                  {badge(discussion.status, "success" if discussion.status == "Answered" else "")}</div>
                  <a href="?page=discussion&discussion={discussion.id}" style="color:white;text-decoration:none">
                    <div class="omni-card-title" style="font-size:.93rem">{discussion.title}</div>
                  </a>
                  <div class="omni-meta"><span>{discussion.author.username if discussion.author else 'Unknown'}</span>
                  <span>{comments} replies</span><span>{format_date(discussion.created_at)}</span></div>
                </div>
                """, unsafe_allow_html=True,
            )
    else:
        st.caption("No discussions yet. Start a research question to invite evidence-based responses.")
    if user:
        with st.expander("Start a repository discussion"):
            with st.form(f"new_repo_discussion_{repo.id}"):
                title = st.text_input("Discussion title")
                body = st.text_area("Context or question", height=100)
                is_question = st.checkbox("This is a research question with an acceptable answer")
                if st.form_submit_button("Post discussion", type="primary"):
                    try:
                        with session_scope() as session:
                            db_repo = get_repository(session, repository_id=repo.id)
                            discussion = create_discussion(session, user, title=title, body=body,
                                                           repository=db_repo, is_question=is_question)
                            discussion_id = discussion.id
                        st.session_state["flash_success"] = "Discussion posted."
                        navigate("discussion", discussion=discussion_id)
                    except Exception as exc:
                        st.error(str(exc))
    else:
        st.caption("Sign in to participate in research discussions.")


def _tab_proposals(user, repo, is_editor: bool) -> None:
    with SessionLocal() as session:
        all_proposals = list_proposals(session, repo)
    if is_editor:
        proposals = all_proposals
    elif user:
        proposals = [p for p in all_proposals if p.contributor_id == user.id]
    else:
        proposals = []
    st.caption("Review decisions are recorded. An accepted proposal does not automatically merge claims or "
               "replace evidence; a repository editor must make any research change with a new revision.")
    if proposals:
        for proposal in proposals:
            with st.expander(f"{proposal.proposal_type} · {proposal.title} · {proposal.status}", expanded=False):
                st.markdown(f'{badge(proposal.status, "success" if proposal.status == "Accepted" else "warning" if proposal.status in {"Open", "Changes Requested"} else "")} '
                            f'<span class="omni-meta">by {proposal.contributor.username if proposal.contributor else "Unknown"} · '
                            f'{format_date(proposal.created_at)}</span>', unsafe_allow_html=True)
                st.markdown(proposal.description)
                if proposal.proposed_changes:
                    st.markdown("**Proposed changes**")
                    st.write(proposal.proposed_changes)
                if proposal.reviews:
                    st.markdown("**Review record**")
                    for review in proposal.reviews:
                        st.markdown(
                            f'<div class="omni-source" style="margin-bottom:7px">'
                            f'<b>{review.reviewer.username if review.reviewer else "Reviewer"}</b> · {review.decision} · '
                            f'{format_date(review.created_at, True)}<br>{review.comment}</div>',
                            unsafe_allow_html=True,
                        )
                if is_editor and proposal.status not in {"Accepted", "Rejected"} and (not user or proposal.contributor_id != user.id):
                    with st.form(f"review_proposal_{proposal.id}"):
                        decision = st.selectbox("Decision", ["Comment", "Request Changes", "Accept", "Reject"],
                                                key=f"decision_{proposal.id}")
                        comment = st.text_area("Review comment", height=80, key=f"review_comment_{proposal.id}")
                        if st.form_submit_button("Record review", type="primary"):
                            try:
                                with session_scope() as session:
                                    db_proposal = session.get(ContributionProposal, proposal.id)
                                    review_proposal(session, db_proposal, user, decision=decision, comment=comment)
                                st.success("Review recorded. The research's evidence was not changed automatically.")
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))
    else:
        empty_state("No proposals yet",
                    "Proposals allow contributors to suggest corrections, references, observations or evidence "
                    "without editing another researcher's repository.", "◇")
    if user and not is_editor:
        with st.expander("＋ Propose a contribution to this repository"):
            with st.form(f"new_proposal_{repo.id}"):
                title = st.text_input("Proposal title")
                ptype = st.selectbox("Proposal type", ["Additional Evidence", "Correction", "Updated Document",
                                                       "New Observation", "New Reference", "Metadata Change"])
                description = st.text_area("What are you proposing?", height=90)
                changes = st.text_area("Proposed changes or evidence details", height=90)
                if st.form_submit_button("Submit proposal for review", type="primary"):
                    try:
                        with session_scope() as session:
                            db_repo = get_repository(session, repository_id=repo.id)
                            create_proposal(session, db_repo, user, title=title, description=description,
                                            proposal_type=ptype, proposed_changes=changes)
                        st.success("Proposal submitted to the repository owner for review.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))


def _tab_history(user, repo, is_editor: bool, fork_info, fork_rows) -> None:
    if repo.fork_of:
        st.info(f"This repository is an independent fork of “{repo.fork_of.title}”. "
                f"The original remains unchanged. Attribution is preserved in the fork record.")
    with SessionLocal() as session:
        revisions = list_revisions(session, repo.id)
    if revisions:
        st.caption(f"{len(revisions)} revisions preserved. Restoring metadata creates a new revision; no history is erased.")
        for revision in revisions:
            with st.expander(f"v{revision.version_number} · {revision.change_description} · {format_date(revision.created_at, True)}"):
                actor = revision.creator.username if revision.creator else "System"
                st.caption(f"By {actor} · {format_date(revision.created_at, True)} · Type: {revision.entity_type}")
                import json as _json
                try:
                    before = _json.loads(revision.previous_metadata or "{}")
                    after = _json.loads(revision.new_metadata or "{}")
                except Exception:
                    before, after = {}, {}
                changes = diff_metadata(before, after)
                if changes:
                    st.dataframe(
                        [{"Field": item["field"].replace("_", " ").title(),
                          "Previous": truncate(str(item["before"]), 100),
                          "New": truncate(str(item["after"]), 100)} for item in changes],
                        use_container_width=True, hide_index=True,
                    )
                else:
                    st.caption("No tracked metadata differences in this revision snapshot.")
                if revision.files:
                    st.caption("Files recorded: " + " · ".join(
                        f"{f.filename} ({f.action}, {f.sha256[:8]}…)" for f in revision.files[:8]))
                if is_editor:
                    if st.button("Restore this version's metadata", key=f"restore_{revision.id}"):
                        try:
                            with session_scope() as session:
                                db_repo = get_repository(session, repository_id=repo.id)
                                restore_metadata(session, db_repo, revision.version_number, user)
                            st.success("Metadata restored as a new revision. File history remains intact.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))
    else:
        st.caption("No revision history available.")
    section_title("Fork this research", "Independent derivative")
    if repo.fork_of:
        st.caption(f"Original repository: {repo.fork_of.title}")
    if fork_info:
        fork_record, forker = fork_info
        st.caption(f"Fork record: original #{fork_record.original_repository_id}, created "
                   f"{format_date(fork_record.created_at)} by {forker.username if forker else 'unknown'}.")
    if fork_rows:
        st.caption("Independent forks of this repository: " + ", ".join(
            f"{forked_repo.title} by {forker.username}" for _record, forker, forked_repo in fork_rows))
    if user and repo.visibility == "Public" and repo.publication_status == "Published":
        with st.form(f"fork_form_{repo.id}"):
            fork_title = st.text_input("Fork title", value=f"Fork of {repo.title}")
            st.caption("The fork is created as a private draft, copies current evidence files, and preserves original attribution.")
            if st.form_submit_button("Create independent fork", type="primary"):
                try:
                    with session_scope() as session:
                        db_repo = get_repository(session, repository_id=repo.id)
                        fork = fork_repository(session, db_repo, user, new_title=fork_title)
                        fork_id = fork.id
                    st.session_state["flash_success"] = "Fork created as a private draft with attribution."
                    navigate("repository", repo=fork_id)
                except Exception as exc:
                    st.error(str(exc))
    elif user is None:
        st.caption("Sign in to fork published public research. Private research cannot be forked.")
    elif user.id == repo.owner_id:
        st.caption("Only published public research can be forked; this draft or private record cannot.")


def _tab_locations(user, repo, is_editor: bool) -> None:
    with SessionLocal() as session:
        db_repo = get_repository(session, repository_id=repo.id)
        locations = list(db_repo.locations)
    st.caption("Coordinates and locations are user-supplied documentation. They are not independently verified by OMNILOGY.")
    points = []
    if repo.latitude is not None and repo.longitude is not None:
        points.append({"name": repo.location_name or "Repository location", "type": "Repository",
                       "lat": repo.latitude, "lon": repo.longitude, "description": ""})
    for location in locations:
        if location.latitude is not None and location.longitude is not None:
            points.append({"name": location.name, "type": location.place_type,
                           "lat": location.latitude, "lon": location.longitude,
                           "description": location.description})
    if points:
        try:
            import folium
            from streamlit_folium import st_folium
            center = [sum(p["lat"] for p in points) / len(points), sum(p["lon"] for p in points) / len(points)]
            fmap = folium.Map(location=center, zoom_start=5, tiles="OpenStreetMap", control_scale=True)
            for point in points:
                folium.Marker(
                    [point["lat"], point["lon"]],
                    popup=f"{point['name']} — {point['type']}",
                    tooltip=point["name"],
                    icon=folium.Icon(color="orange", icon="info-sign"),
                ).add_to(fmap)
            st_folium(fmap, height=420, use_container_width=True, returned_objects=[])
        except Exception:
            st.info("The interactive map could not be rendered; location records are listed below.")
        st.dataframe(points, use_container_width=True, hide_index=True)
    else:
        empty_state("No mapped locations", "Add a research location with coordinates to place this work geographically.", "⌖")
    if locations:
        st.markdown("**Research locations**")
        for location in locations:
            cols = st.columns([3, 1.2, 1])
            cols[0].markdown(f"**{location.name}**  \n{location.place_type} · {location.description or 'No note'}")
            cols[1].caption(f"{location.latitude}, {location.longitude}" if location.latitude is not None else "No coordinates")
            if is_editor and cols[2].button("Remove", key=f"del_location_{location.id}"):
                try:
                    with session_scope() as session:
                        db_repo = get_repository(session, repository_id=repo.id)
                        delete_research_location(session, db_repo, user, location.id)
                    st.success("Location removed.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
    if is_editor:
        with st.expander("＋ Add a documented location"):
            with st.form(f"add_location_{repo.id}"):
                name = st.text_input("Location name")
                place_type = st.selectbox("Place type", LOCATION_TYPES)
                c1, c2 = st.columns(2)
                lat = c1.number_input("Latitude", min_value=-90.0, max_value=90.0, value=None, format="%.5f",
                                      key=f"loc_lat_{repo.id}")
                lon = c2.number_input("Longitude", min_value=-180.0, max_value=180.0, value=None, format="%.5f",
                                      key=f"loc_lon_{repo.id}")
                note = st.text_input("Brief context")
                if st.form_submit_button("Add location", type="primary"):
                    try:
                        with session_scope() as session:
                            db_repo = get_repository(session, repository_id=repo.id)
                            add_research_location(session, db_repo, user, name=name, place_type=place_type,
                                                  latitude=lat, longitude=lon, description=note)
                        st.success("Research location added.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))


def _tab_settings(user, repo, is_editor: bool, can_manage: bool, is_owner: bool) -> None:
    with SessionLocal() as session:
        db_repo = get_repository(session, repository_id=repo.id)
        memberships = list(session.scalars(select(Organization).join(
            OrganizationMember, OrganizationMember.organization_id == Organization.id
        ).where(OrganizationMember.user_id == user.id)).all())
    section_title("Repository metadata", "Every change creates a revision")
    with st.form(f"edit_repo_{repo.id}"):
        title = st.text_input("Title", value=repo.title)
        description = st.text_area("Description", value=repo.description, height=120)
        c1, c2 = st.columns(2)
        with c1:
            domain = st.selectbox("Domain", DOMAINS, index=DOMAINS.index(repo.domain) if repo.domain in DOMAINS else 0)
            subcats = DOMAIN_SUBCATEGORIES.get(domain, [])
            subcat_options = [""] + subcats
            subcategory = st.selectbox("Subcategory", subcat_options,
                                       index=subcat_options.index(repo.subcategory) if repo.subcategory in subcat_options else 0)
            license_choice = st.selectbox("Rights / license", LICENSES,
                                          index=LICENSES.index(repo.license) if repo.license in LICENSES else 0)
        with c2:
            tags_raw = st.text_input("Tags", value=", ".join(tag.name for tag in repo.tags))
            language = st.text_input("Language", value=repo.language)
            org_options = [0] + [org.id for org in memberships]
            org_id = st.selectbox(
                "Organization", org_options,
                index=org_options.index(repo.organization_id) if repo.organization_id in org_options else 0,
                format_func=lambda value: "No organization" if value == 0 else next(o.name for o in memberships if o.id == value),
            )
        l1, l2, l3 = st.columns([2, 1, 1])
        location_name = l1.text_input("Place name", value=repo.location_name)
        latitude = l2.number_input("Latitude", min_value=-90.0, max_value=90.0,
                                   value=repo.latitude, format="%.5f", key=f"edit_lat_{repo.id}")
        longitude = l3.number_input("Longitude", min_value=-180.0, max_value=180.0,
                                    value=repo.longitude, format="%.5f", key=f"edit_lon_{repo.id}")
        change_note = st.text_input("Change description", value="Repository metadata updated")
        save = st.form_submit_button("Save metadata and record revision", type="primary")
    if save:
        try:
            with session_scope() as session:
                db_repo = get_repository(session, repository_id=repo.id)
                update_repository(
                    session, db_repo, user,
                    changes={
                        "title": title, "description": description, "domain": domain,
                        "subcategory": subcategory, "tags": [t.strip() for t in tags_raw.split(",") if t.strip()],
                        "license": license_choice, "language": language,
                        "organization_id": org_id or None, "location_name": location_name,
                        "latitude": latitude, "longitude": longitude,
                    },
                    change_description=change_note,
                )
            st.success("Repository metadata saved. A revision was recorded.")
            st.rerun()
        except Exception as exc:
            st.error(str(exc))
    section_title("Publication & visibility", "Private research is excluded from search")
    pcols = st.columns(3)
    with pcols[0]:
        if st.button("Publish to discovery" if repo.publication_status != "Published" else "Unpublish to draft",
                     key="pub_toggle", type="primary" if repo.publication_status != "Published" else "secondary",
                     use_container_width=True):
            try:
                with session_scope() as session:
                    db_repo = get_repository(session, repository_id=repo.id)
                    set_publication_status(session, db_repo, user,
                                           "Draft" if repo.publication_status == "Published" else "Published")
                st.success("Publication status updated.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
    with pcols[1]:
        if st.button("Archive repository", key="archive_repo", use_container_width=True,
                     disabled=repo.publication_status == "Archived"):
            try:
                with session_scope() as session:
                    db_repo = get_repository(session, repository_id=repo.id)
                    set_publication_status(session, db_repo, user, "Archived")
                st.success("Repository archived. Its history remains preserved.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
    with pcols[2]:
        new_visibility = "Private" if repo.visibility == "Public" else "Public"
        if st.button(f"Make {new_visibility.lower()}", key="vis_toggle", use_container_width=True):
            try:
                with session_scope() as session:
                    db_repo = get_repository(session, repository_id=repo.id)
                    set_visibility(session, db_repo, user, new_visibility)
                st.success(f"Repository is now {new_visibility.lower()}.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
    st.caption(f"Visibility: {repo.visibility} · Publication: {repo.publication_status}. "
               "Publishing requires Public visibility; setting Private automatically unpublishes.")
    section_title("Collaborators", "Owner-controlled access")
    if repo.collaborators:
        for collab in repo.collaborators:
            cols = st.columns([3, 1.5, 1])
            name = collab.user.profile.full_name if collab.user.profile and collab.user.profile.full_name else collab.user.username
            cols[0].markdown(f"**{name}** · @{collab.user.username}")
            cols[1].caption(collab.role)
            if can_manage and cols[2].button("Remove", key=f"remove_collab_{collab.id}"):
                try:
                    with session_scope() as session:
                        db_repo = get_repository(session, repository_id=repo.id)
                        remove_collaborator(session, db_repo, user, collab.user_id)
                    st.success("Collaborator removed.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
    else:
        st.caption("No collaborators.")
    if can_manage:
        with st.form(f"add_collab_{repo.id}"):
            identity = st.text_input("Collaborator username or email")
            role = st.text_input("Collaboration role", value="Contributor")
            if st.form_submit_button("Add collaborator", type="primary"):
                try:
                    with session_scope() as session:
                        target = find_user(session, identity)
                        if target is None:
                            raise ValidationError("No active account matches that username or email.")
                        db_repo = get_repository(session, repository_id=repo.id)
                        add_collaborator(session, db_repo, user, target, role)
                    st.success("Collaborator added and notified.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
    if can_delete_repository(user, repo):
        section_title("Danger zone", "Deletion is a recorded state change")
        st.warning("Deletion hides the repository from all non-admin views. Stored evidence files and revision records "
                   "are preserved for audit. This action cannot be undone in the interface.")
        with st.form(f"delete_repo_{repo.id}"):
            confirm = st.text_input(f"Type the exact title to confirm: {repo.title}")
            if st.form_submit_button("Move repository to deleted state"):
                try:
                    with session_scope() as session:
                        db_repo = get_repository(session, repository_id=repo.id)
                        delete_repository(session, db_repo, user, confirm)
                    st.session_state["flash_success"] = "Repository moved to the deleted state."
                    navigate("repositories")
                except Exception as exc:
                    st.error(str(exc))
