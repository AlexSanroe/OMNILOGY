"""Research knowledge graph using NetworkX and Plotly."""
from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

import networkx as nx
import plotly.graph_objects as go

from config.constants import ENTITY_TYPES, RELATIONSHIP_TYPES
from config.theme import COLORS
from core.permissions import can_moderate, is_authenticated, require
from core.validation import ValidationError, clean_text, validate_title
from database.models import Entity, EntityRelationship, Repository, User

TYPE_COLORS = {
    "Person": "#F47721",
    "Researcher": "#FF913D",
    "Civilization": "#C99A58",
    "Historical Event": "#D4C28C",
    "Archaeological Site": "#9AB27A",
    "Artifact": "#B07C56",
    "Species": "#72A998",
    "Fossil": "#A68F6F",
    "Plant": "#75A86C",
    "Geographic Place": "#6F91B8",
    "Research Publication": "#B79BD0",
    "Discovery": "#E0B35E",
    "Organization": "#8F8F9A",
}


def create_entity(
    session: Session,
    creator: User,
    *,
    name: str,
    entity_type: str,
    description: str = "",
    repository_id: int | None = None,
    source: str = "",
) -> Entity:
    require(is_authenticated(creator), "Sign in to propose knowledge entities.")
    name = validate_title(name, "Entity name")
    if entity_type not in ENTITY_TYPES:
        raise ValidationError("Choose a valid entity type.")
    if repository_id:
        repo = session.get(Repository, repository_id)
        if repo is None or repo.is_deleted:
            raise ValidationError("The linked repository was not found.")
    existing = session.scalar(select(Entity.id).where(
        Entity.name == name, Entity.entity_type == entity_type))
    if existing:
        raise ValidationError("This entity already exists in the knowledge graph.")
    entity = Entity(
        name=name,
        entity_type=entity_type,
        description=clean_text(description, max_length=10000),
        repository_id=repository_id or None,
        source=clean_text(source, max_length=300, allow_newlines=False)
        or f"User-proposed by {creator.username}",
        created_by=creator.id,
    )
    session.add(entity)
    session.flush()
    return entity


def create_relationship(
    session: Session,
    creator: User,
    *,
    source_entity_id: int,
    target_entity_id: int,
    relationship_type: str,
    description: str = "",
    source_note: str = "",
) -> EntityRelationship:
    require(is_authenticated(creator), "Sign in to propose knowledge relationships.")
    if relationship_type not in RELATIONSHIP_TYPES:
        raise ValidationError("Choose a valid relationship type.")
    if source_entity_id == target_entity_id:
        raise ValidationError("An entity cannot be related to itself.")
    source = session.get(Entity, source_entity_id)
    target = session.get(Entity, target_entity_id)
    if not source or not target:
        raise ValidationError("Both entities must exist.")
    duplicate = session.scalar(select(EntityRelationship.id).where(
        EntityRelationship.source_entity_id == source_entity_id,
        EntityRelationship.target_entity_id == target_entity_id,
        EntityRelationship.relationship_type == relationship_type,
    ))
    if duplicate:
        raise ValidationError("This relationship already exists.")
    rel = EntityRelationship(
        source_entity_id=source_entity_id,
        target_entity_id=target_entity_id,
        relationship_type=relationship_type,
        description=clean_text(description, max_length=5000),
        source_note=clean_text(source_note, max_length=500, allow_newlines=False)
        or f"User-proposed by {creator.username}; not independently verified.",
        created_by=creator.id,
    )
    session.add(rel)
    session.flush()
    return rel


def _visible_entity_stmt():
    public_repo_ids = select(Repository.id).where(
        Repository.visibility == "Public", Repository.publication_status == "Published")
    return select(Entity).where(or_(
        Entity.repository_id.is_(None),
        Entity.repository_id.in_(public_repo_ids),
    ))


def list_entities(session: Session, *, entity_type: str | None = None, limit: int = 500) -> list[Entity]:
    stmt = _visible_entity_stmt().options(selectinload(Entity.repository))
    if entity_type:
        stmt = stmt.where(Entity.entity_type == entity_type)
    return list(session.scalars(stmt.order_by(Entity.name).limit(limit)).all())


def list_relationships(session: Session, *, limit: int = 1000) -> list[EntityRelationship]:
    visible_ids = select(Entity.id).where(or_(
        Entity.repository_id.is_(None),
        Entity.repository_id.in_(select(Repository.id).where(
            Repository.visibility == "Public", Repository.publication_status == "Published")),
    ))
    return list(session.scalars(select(EntityRelationship).where(
        EntityRelationship.source_entity_id.in_(visible_ids),
        EntityRelationship.target_entity_id.in_(visible_ids),
    ).options(
        selectinload(EntityRelationship.source_entity),
        selectinload(EntityRelationship.target_entity),
    ).order_by(EntityRelationship.created_at.desc()).limit(limit)).all())


def build_graph(session: Session, *, entity_type: str | None = None) -> nx.MultiDiGraph:
    entities = list_entities(session, entity_type=entity_type)
    allowed = {entity.id for entity in entities}
    graph = nx.MultiDiGraph()
    for entity in entities:
        graph.add_node(entity.id, label=entity.name, entity_type=entity.entity_type,
                       description=entity.description)
    for relationship in list_relationships(session):
        if relationship.source_entity_id in allowed and relationship.target_entity_id in allowed:
            graph.add_edge(
                relationship.source_entity_id,
                relationship.target_entity_id,
                key=relationship.id,
                label=relationship.relationship_type,
                source_note=relationship.source_note,
            )
    return graph


def graph_figure(session: Session, *, entity_type: str | None = None, max_nodes: int = 150) -> go.Figure:
    graph = build_graph(session, entity_type=entity_type)
    if graph.number_of_nodes() > max_nodes:
        degrees = sorted(graph.degree, key=lambda item: item[1], reverse=True)
        keep = [node for node, _ in degrees[:max_nodes]]
        graph = graph.subgraph(keep).copy()
    if graph.number_of_nodes() == 0:
        fig = go.Figure()
        fig.add_annotation(text="No knowledge entities have been added yet.",
                           x=0.5, y=0.5, showarrow=False, font={"color": COLORS["muted"], "size": 14})
    else:
        # Deterministic layout avoids the graph moving on every Streamlit rerun.
        pos = nx.spring_layout(graph, seed=42, k=0.9 / max(graph.number_of_nodes() ** 0.5, 1), iterations=45)
        edge_x: list[float] = []
        edge_y: list[float] = []
        for source, target, _key in graph.edges(keys=True):
            x0, y0 = pos[source]
            x1, y1 = pos[target]
            edge_x.extend([x0, x1, None])
            edge_y.extend([y0, y1, None])
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=edge_x, y=edge_y, mode="lines",
            line={"width": 1, "color": "#44444B"}, hoverinfo="none", showlegend=False,
        ))
        for node_type in sorted({data["entity_type"] for _, data in graph.nodes(data=True)}):
            nodes = [(node, data) for node, data in graph.nodes(data=True) if data["entity_type"] == node_type]
            fig.add_trace(go.Scatter(
                x=[pos[node][0] for node, _ in nodes],
                y=[pos[node][1] for node, _ in nodes],
                mode="markers+text",
                name=node_type,
                text=[data["label"] for _, data in nodes],
                textposition="top center",
                textfont={"size": 9, "color": COLORS["text"]},
                hovertext=[f"{data['entity_type']}<br>{data['label']}<br>{data['description'][:160]}"
                           for _, data in nodes],
                hoverinfo="text",
                marker={
                    "size": 13,
                    "color": TYPE_COLORS.get(node_type, "#A7A7AD"),
                    "line": {"width": 1, "color": "#0B0B0D"},
                },
            ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": COLORS["text"], "family": "Inter, sans-serif"},
        margin={"l": 10, "r": 10, "t": 10, "b": 10},
        height=620,
        hoverlabel={"bgcolor": COLORS["surface_2"], "font_color": COLORS["text"]},
        legend={"orientation": "h", "y": -0.05, "font": {"size": 10}},
        xaxis={"showgrid": False, "zeroline": False, "visible": False},
        yaxis={"showgrid": False, "zeroline": False, "visible": False},
    )
    return fig


def can_manage_entity(user: User | None, entity: Entity) -> bool:
    return is_authenticated(user) and (entity.created_by == user.id or can_moderate(user))
