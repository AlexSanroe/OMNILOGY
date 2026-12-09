"""Digital museum: collections, object documentation and provenance records."""
from __future__ import annotations

import streamlit as st

from components.cards import badge, empty_state, esc, page_header, section_title
from components.sidebar import navigate
from config.constants import MUSEUM_OBJECT_CATEGORIES
from core.storage import read_file_bytes
from core.utilities import format_date, human_size, truncate
from database.connection import SessionLocal, session_scope
from database.models import Organization, OrganizationMember, Repository
from services.museum_service import (
    add_attachment,
    can_manage_object,
    create_collection,
    create_object,
    get_collection,
    get_object,
    list_collections,
    list_objects,
    object_image_bytes,
    update_object,
)
from sqlalchemy import select


def render(user) -> None:
    value = st.query_params.get("object")
    if isinstance(value, list):
        value = value[0] if value else None
    try:
        object_id = int(value) if value else None
    except (TypeError, ValueError):
        object_id = None
    if object_id:
        _detail(user, object_id)
    else:
        _browse(user)


def _browse(user) -> None:
    page_header(
        "Digital museum",
        "Document the material world",
        "Collections preserve object records, provenance, rights and source research. OMNILOGY hosts "
        "digital documentation only; no physical object changes hands. Fictional demonstration objects "
        "are clearly labelled.",
    )
    with SessionLocal() as session:
        collections = list_collections(session)
        objects = list_objects(session, limit=200)
    c1, c2 = st.columns([2.2, 1.2])
    with c1:
        search = st.text_input("Search museum objects", key="museum_search")
    with c2:
        category = st.selectbox("Object category", ["All categories"] + MUSEUM_OBJECT_CATEGORIES,
                                key="museum_category")
    with SessionLocal() as session:
        objects = list_objects(
            session, search=search, limit=200,
            category=None if category == "All categories" else category,
        )
    collection_tab, object_tab = st.tabs(["Objects", "Collections"])
    with collection_tab:
        if objects:
            st.caption(f"{len(objects):,} object records")
            cols = st.columns(3)
            for idx, obj in enumerate(objects):
                with cols[idx % 3]:
                    _object_card(obj)
                    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
        else:
            empty_state("No object records match",
                        "Try a broader search or another category.", "◫")
    with object_tab:
        if collections:
            for collection in collections:
                st.markdown(
                    f"""
                    <div class="omni-card">
                      <div>{badge("DEMO", "demo") if collection.is_demo else ""}</div>
                      <div class="omni-card-title">{esc(collection.name)}</div>
                      <div class="omni-card-text">{esc(truncate(collection.description, 220))}</div>
                      <div class="omni-meta">
                        <span>{len(collection.objects)} objects</span>
                        <span>{esc(collection.organization.name if collection.organization else "Independent")}</span>
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            empty_state("No museum collections yet",
                        "Create a collection to begin documenting objects with provenance and rights.", "◫")
    if user is not None:
        create_tab, object_create_tab = st.tabs(["Create a collection", "Document an object"])
        with create_tab:
            _collection_form(user)
        with object_create_tab:
            _object_form(user, collections)
    else:
        st.markdown(
            '<div class="omni-nav-note" style="margin-top:16px">Sign in to create collections and '
            'document objects. Visitors may browse all public museum records.</div>',
            unsafe_allow_html=True,
        )


def _object_card(obj) -> None:
    image = object_image_bytes(obj)
    if image:
        st.image(image, use_container_width=True)
    st.markdown(
        f"""
        <div class="omni-card" style="margin-top:{0 if image else 0}px">
          <div>{badge(obj.object_category, "accent")}{badge("DEMO", "demo") if obj.is_demo else ""}</div>
          <a href="?page=museum&object={obj.id}" style="color:inherit;text-decoration:none">
            <div class="omni-card-title">{esc(obj.title)}</div>
          </a>
          <div class="omni-card-text">{esc(truncate(obj.description, 140))}</div>
          <div class="omni-meta"><span>{esc(obj.collection.name if obj.collection else "Unassigned")}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _collection_form(user) -> None:
    with SessionLocal() as session:
        orgs = list(session.scalars(select(Organization).join(
            OrganizationMember, OrganizationMember.organization_id == Organization.id
        ).where(OrganizationMember.user_id == user.id)).all())
    with st.form("museum_collection_form"):
        name = st.text_input("Collection name")
        description = st.text_area("Collection scope", height=110)
        org_options = [0] + [org.id for org in orgs]
        org_id = st.selectbox(
            "Associated organization", org_options,
            format_func=lambda value: "No organization" if value == 0 else next(
                org.name for org in orgs if org.id == value),
        )
        submitted = st.form_submit_button("Create collection", type="primary")
    if submitted:
        try:
            with session_scope() as session:
                create_collection(session, user, name=name, description=description,
                                  organization_id=org_id or None)
            st.success("Museum collection created.")
            st.rerun()
        except Exception as exc:
            st.error(str(exc))


def _object_form(user, collections) -> None:
    if not collections:
        st.info("Create a collection first, then document objects inside it.")
        return
    with SessionLocal() as session:
        public_repos = list(session.scalars(select(Repository).where(
            Repository.visibility == "Public", Repository.publication_status == "Published",
            Repository.is_deleted.is_(False)).order_by(Repository.title).limit(250)).all())
    collection_options = [collection.id for collection in collections]
    labels = {collection.id: collection.name for collection in collections}
    with st.form("museum_object_form"):
        collection_id = st.selectbox("Collection", collection_options,
                                     format_func=lambda value: labels[value])
        title = st.text_input("Object / record name")
        c1, c2 = st.columns(2)
        with c1:
            obj_category = st.selectbox("Object category", MUSEUM_OBJECT_CATEGORIES)
            current_repository = st.text_input("Current repository", placeholder="holding institution or collection")
        with c2:
            physical_location = st.text_input("Physical location", placeholder="storage, gallery, not applicable")
            rights = st.text_input("Rights statement", placeholder="e.g. CC0, All Rights Reserved, permission granted")
        description = st.text_area("Factual description", height=120,
                                   help="Describe the object as documented. Do not assert unverified identification.")
        context = st.text_area("Context and provenance notes", height=100)
        c3, c4 = st.columns(2)
        creator_source = c3.text_input("Creator / source")
        date_provenance = c4.text_input("Date or provenance period")
        repo_options = [0] + [repo.id for repo in public_repos]
        related_repo = st.selectbox(
            "Source research repository", repo_options,
            format_func=lambda value: "Not linked" if value == 0 else next(
                repo.title for repo in public_repos if repo.id == value),
        )
        image = st.file_uploader("Object image", type=["png", "jpg", "jpeg", "gif", "webp", "tif", "tiff"],
                                 help="Optional. Images are stored as managed files.")
        submitted = st.form_submit_button("Document object", type="primary")
    if submitted:
        try:
            with session_scope() as session:
                collection = get_collection(session, collection_id)
                create_object(
                    session, collection, user, title=title, description=description,
                    object_category=obj_category, context=context,
                    current_repository=current_repository, physical_location=physical_location,
                    creator_source=creator_source, date_provenance=date_provenance, rights=rights,
                    related_repository_id=related_repo or None,
                    image_file=image.getvalue() if image else None,
                    image_filename=image.name if image else "",
                    image_mime=image.type if image else "",
                )
            st.success("Object record documented.")
            st.rerun()
        except Exception as exc:
            st.error(str(exc))


def _detail(user, object_id: int) -> None:
    with SessionLocal() as session:
        obj = get_object(session, object_id)
        if obj is None:
            page_header("Museum object", "Object record not found", "It may have been removed.")
            if st.button("Browse digital museum", type="primary"):
                navigate("museum")
            return
        collection = obj.collection
        related = obj.related_repository
        can_manage = can_manage_object(user, obj)
        st.markdown(
            f"""
            <div class="omni-page-head">
              <div class="omni-kicker">Digital museum · {esc(obj.object_category)}</div>
              <div style="display:flex;flex-wrap:wrap;gap:7px;margin-bottom:8px">
                {badge(obj.object_category, "accent")}{badge("DEMO", "demo") if obj.is_demo else ""}
              </div>
              <h1>{esc(obj.title)}</h1>
              <p>{esc(collection.name if collection else "Unassigned collection")}
              {' · ' + esc(related.title) if related else ''} · Documented {esc(format_date(obj.created_at))}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if obj.is_demo:
            st.warning("DEMONSTRATION OBJECT — fictional documentation only. This is not a photograph "
                       "or record of a real artifact.")
        image = object_image_bytes(obj)
        left, right = st.columns([1.15, 1], gap="large")
        with left:
            if image:
                st.image(image, caption=f"{obj.image_filename or obj.title} · user-supplied documentation image",
                         use_container_width=True)
            else:
                st.markdown(
                    '<div class="omni-empty" style="padding:42px 20px"><div class="omni-empty-icon">◫</div>'
                    '<h3>No documentation image</h3><p>This record contains text and metadata only.</p></div>',
                    unsafe_allow_html=True,
                )
            st.caption("Images are shown exactly as uploaded. OMNILOGY does not authenticate artifacts.")
        with right:
            st.markdown(obj.description or "_No description._")
            st.markdown(
                f"""
                <div class="omni-card" style="margin-top:14px">
                  <div class="omni-stat-label">Object record</div>
                  <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:10px;font-size:.82rem">
                    <div><span style="color:#8F8F97">Collection</span><br>{esc(collection.name if collection else 'Unassigned')}</div>
                    <div><span style="color:#8F8F97">Category</span><br>{esc(obj.object_category)}</div>
                    <div><span style="color:#8F8F97">Current repository</span><br>{esc(obj.current_repository or 'Not specified')}</div>
                    <div><span style="color:#8F8F97">Physical location</span><br>{esc(obj.physical_location or 'Not specified')}</div>
                    <div><span style="color:#8F8F97">Creator / source</span><br>{esc(obj.creator_source or 'Not specified')}</div>
                    <div><span style="color:#8F8F97">Date / provenance</span><br>{esc(obj.date_provenance or 'Not specified')}</div>
                    <div><span style="color:#8F8F97">Rights</span><br>{esc(obj.rights or 'Not specified')}</div>
                    <div><span style="color:#8F8F97">Related research</span><br>
                      {'<a href="?page=repository&repo=' + str(related.id) + '" style="color:#F47721">' + esc(related.title) + '</a>' if related else 'Not linked'}</div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if obj.context:
                st.markdown("**Context and provenance notes**")
                st.write(obj.context)
        if obj.attachments:
            section_title("Additional media", "Scans, video and 3D files")
            for attachment in obj.attachments:
                cols = st.columns([3, 1.2, 1])
                cols[0].markdown(f"**{esc(attachment.original_filename)}**")
                cols[1].caption(human_size(attachment.size_bytes))
                try:
                    data = read_file_bytes(attachment.relative_path, max_bytes=200 * 1024 * 1024)
                    cols[2].download_button("Download", data=data,
                                            file_name=attachment.original_filename,
                                            mime=attachment.mime_type or "application/octet-stream",
                                            key=f"attach_dl_{attachment.id}")
                except Exception:
                    cols[2].caption("File unavailable")
        if can_manage:
            with SessionLocal() as session:
                public_repos = list(session.scalars(select(Repository).where(
                    Repository.visibility == "Public", Repository.publication_status == "Published",
                    Repository.is_deleted.is_(False)).order_by(Repository.title).limit(250)).all())
            repo_options = [0] + [repo.id for repo in public_repos]
            repo_labels = {repo.id: repo.title for repo in public_repos}
            with st.expander("Edit object record"):
                with st.form(f"museum_edit_{obj.id}"):
                    edit_title = st.text_input("Object / record name", value=obj.title)
                    category_index = (MUSEUM_OBJECT_CATEGORIES.index(obj.object_category)
                                      if obj.object_category in MUSEUM_OBJECT_CATEGORIES else 0)
                    edit_category = st.selectbox("Object category", MUSEUM_OBJECT_CATEGORIES,
                                                 index=category_index)
                    edit_description = st.text_area("Factual description", value=obj.description, height=110)
                    edit_context = st.text_area("Context and provenance notes", value=obj.context, height=90)
                    ec1, ec2 = st.columns(2)
                    edit_current_repo = ec1.text_input("Current repository", value=obj.current_repository)
                    edit_location = ec2.text_input("Physical location", value=obj.physical_location)
                    ec3, ec4 = st.columns(2)
                    edit_creator = ec3.text_input("Creator / source", value=obj.creator_source)
                    edit_dates = ec4.text_input("Date or provenance period", value=obj.date_provenance)
                    edit_rights = st.text_input("Rights statement", value=obj.rights)
                    edit_related = st.selectbox(
                        "Source research repository", repo_options,
                        index=repo_options.index(obj.related_repository_id)
                        if obj.related_repository_id in repo_options else 0,
                        format_func=lambda value: "Not linked" if value == 0
                        else repo_labels.get(value, "Unavailable repository"),
                    )
                    if st.form_submit_button("Save object record", type="primary"):
                        try:
                            with session_scope() as session:
                                db_obj = get_object(session, obj.id)
                                update_object(session, db_obj, user, changes={
                                    "title": edit_title, "object_category": edit_category,
                                    "description": edit_description, "context": edit_context,
                                    "current_repository": edit_current_repo,
                                    "physical_location": edit_location,
                                    "creator_source": edit_creator,
                                    "date_provenance": edit_dates, "rights": edit_rights,
                                    "related_repository_id": edit_related or None,
                                })
                            st.success("Object record updated.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))
            with st.expander("＋ Attach additional media"):
                with st.form(f"museum_attach_{obj.id}"):
                    upload = st.file_uploader("File", key=f"museum_attach_file_{obj.id}",
                                              type=["pdf", "png", "jpg", "jpeg", "webp", "gif",
                                                    "mp4", "webm", "glb", "gltf", "txt", "csv"])
                    if st.form_submit_button("Attach file", type="primary"):
                        if upload is None:
                            st.error("Choose a file to attach.")
                        else:
                            try:
                                with session_scope() as session:
                                    db_obj = get_object(session, obj.id)
                                    add_attachment(session, db_obj, user, upload.getvalue(),
                                                   filename=upload.name, mime_type=upload.type or "")
                                st.success("Media attached to the object record.")
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))
        st.markdown(
            '<div class="omni-nav-note" style="margin-top:18px">OMNILOGY does not verify ownership, '
            'provenance or legal title. Copyright and cultural-heritage permissions remain the '
            'responsibility of the uploader.</div>',
            unsafe_allow_html=True,
        )
        if st.button("← Back to digital museum", key="museum_back"):
            navigate("museum")
