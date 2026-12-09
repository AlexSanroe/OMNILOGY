"""Connected knowledge: entities, relationships and an explorable graph."""
from __future__ import annotations

import streamlit as st
from sqlalchemy import select

from components.cards import empty_state, esc, page_header
from config.constants import ENTITY_TYPES, RELATIONSHIP_TYPES
from database.connection import SessionLocal, session_scope
from database.models import Repository
from services.knowledge_graph_service import (
    build_graph,
    create_entity,
    create_relationship,
    graph_figure,
    list_entities,
    list_relationships,
)


def render(user) -> None:
    page_header(
        "Knowledge graph",
        "How research, places, objects and organizations connect",
        "Entities and relationships are user-proposed records with stated sources. A connection in "
        "this graph is a documented assertion or a proposed link — not an automatically verified fact.",
    )
    with SessionLocal() as session:
        entities = list_entities(session)
        relationships = list_relationships(session)
    if not entities:
        empty_state("The knowledge graph is empty",
                    "Create entities and relationships to begin mapping research connections.", "◎")
    else:
        m1, m2, m3 = st.columns(3)
        m1.metric("Entities", len(entities))
        m2.metric("Relationships", len(relationships))
        m3.metric("Entity types", len({entity.entity_type for entity in entities}))
        filter_cols = st.columns([1.4, 1.4, 2])
        with filter_cols[0]:
            type_filter = st.selectbox("Filter entity type", ["All types"] + ENTITY_TYPES,
                                       key="graph_type_filter")
        with filter_cols[1]:
            max_nodes = st.slider("Maximum nodes", 25, 250, 150, 25, key="graph_max_nodes")
        with SessionLocal() as session:
            fig = graph_figure(
                session,
                entity_type=None if type_filter == "All types" else type_filter,
                max_nodes=max_nodes,
            )
            graph = build_graph(session, entity_type=None if type_filter == "All types" else type_filter)
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        st.caption(f"{graph.number_of_nodes()} nodes and {graph.number_of_edges()} visible relationships. "
                   "Drag to explore; hover to read labels. Node colour indicates entity type.")
        graph_tab, entity_tab, relation_tab = st.tabs(["Entities", "Relationships", "Add knowledge"])
        with graph_tab:
            with SessionLocal() as session:
                rows = list_entities(session, entity_type=None if type_filter == "All types" else type_filter)
                for entity in rows:
                    with st.expander(f"{entity.entity_type} · {entity.name}"):
                        st.markdown(entity.description or "_No description._")
                        st.caption(f"Source: {entity.source or 'Not stated'}")
                        if entity.repository:
                            st.markdown(
                                f'Linked research: <a href="?page=repository&repo={entity.repository.id}" '
                                f'style="color:#F47721">{esc(entity.repository.title)}</a>',
                                unsafe_allow_html=True,
                            )
                        if entity.is_demo:
                            st.warning("DEMONSTRATION ENTITY — fictional record.")
        with relation_tab:
            if relationships:
                st.dataframe(
                    [{
                        "Source": relationship.source_entity.name,
                        "Relationship": relationship.relationship_type,
                        "Target": relationship.target_entity.name,
                        "Source note": relationship.source_note or "",
                    } for relationship in relationships],
                    use_container_width=True, hide_index=True,
                )
                st.caption("Relationships are assertions supplied by contributors. Read the source note "
                           "and linked research before relying on a connection.")
            else:
                st.caption("No relationships have been recorded.")
        with st.expander("＋ Add a knowledge entity or relationship", expanded=False):
            if user is None:
                st.info("Sign in to propose knowledge entities and relationships.")
            else:
                _add_forms(user, entities)


def _add_forms(user, entities) -> None:
    entity_tab, relation_tab = st.tabs(["New entity", "New relationship"])
    with entity_tab:
        with SessionLocal() as session:
            public_repos = list(session.scalars(select(Repository).where(
                Repository.visibility == "Public", Repository.publication_status == "Published",
                Repository.is_deleted.is_(False)).order_by(Repository.title).limit(250)).all())
        with st.form("new_entity_form"):
            name = st.text_input("Entity name")
            c1, c2 = st.columns(2)
            with c1:
                entity_type = st.selectbox("Entity type", ENTITY_TYPES)
            with c2:
                repo_options = [0] + [repo.id for repo in public_repos]
                repo_id = st.selectbox(
                    "Linked public research", repo_options,
                    format_func=lambda value: "No linked repository" if value == 0 else next(
                        repo.title for repo in public_repos if repo.id == value),
                )
            description = st.text_area("Description", height=100)
            source = st.text_input("Source note", placeholder="Where does this entity come from?")
            if st.form_submit_button("Propose entity", type="primary"):
                try:
                    with session_scope() as session:
                        create_entity(session, user, name=name, entity_type=entity_type,
                                      description=description, repository_id=repo_id or None,
                                      source=source)
                    st.success("Entity added. It is a user-proposed record; verify against its source.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
    with relation_tab:
        if len(entities) < 2:
            st.info("At least two entities are needed before a relationship can be created.")
            return
        options = [entity.id for entity in entities]
        labels = {entity.id: f"{entity.name} · {entity.entity_type}" for entity in entities}
        with st.form("new_relationship_form"):
            source_id = st.selectbox("Source entity", options, format_func=lambda value: labels[value])
            target_id = st.selectbox("Target entity", options, index=1, format_func=lambda value: labels[value])
            relationship_type = st.selectbox("Relationship", RELATIONSHIP_TYPES)
            description = st.text_area("Description", height=90)
            source_note = st.text_input("Source note", placeholder="Evidence or rationale for this link")
            if st.form_submit_button("Propose relationship", type="primary"):
                try:
                    with session_scope() as session:
                        create_relationship(session, user, source_entity_id=source_id,
                                            target_entity_id=target_id,
                                            relationship_type=relationship_type,
                                            description=description, source_note=source_note)
                    st.success("Relationship added as a user-proposed assertion.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
