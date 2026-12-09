"""Museum documentation, knowledge graph and analytics tests."""
from __future__ import annotations

import io

import pytest
from PIL import Image

from core.validation import ValidationError
from services.analytics_service import (
    domain_distribution,
    platform_health,
    public_stats,
)
from services.knowledge_graph_service import (
    build_graph,
    create_entity,
    create_relationship,
    list_entities,
    list_relationships,
)
from services.museum_service import (
    add_attachment,
    can_manage_object,
    create_collection,
    create_object,
    get_object,
    list_collections,
    list_objects,
    object_image_bytes,
    update_object,
)
from support import make_repository


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), "#F47721").save(buffer, format="PNG")
    return buffer.getvalue()


def test_museum_object_image_attachment_and_permissions(session, user, other_user):
    collection = create_collection(
        session, user, name="Test Teaching Collection",
        description="A fictional teaching collection used to test object documentation.",
    )
    obj = create_object(
        session, collection, user,
        title="Test Documented Object",
        description="A factual test description for a non-existent teaching object.",
        object_category="Artifact",
        context="Created for an automated test; no real artifact is represented.",
        rights="CC0",
        image_file=_png_bytes(),
        image_filename="object_test.png",
        image_mime="image/png",
    )
    assert obj.collection_id == collection.id
    assert obj.image_relative_path
    assert object_image_bytes(obj)
    assert can_manage_object(user, obj) is True
    assert can_manage_object(other_user, obj) is False
    attachment = add_attachment(session, obj, user, b"scan-level test data",
                                filename="object_scan.txt", mime_type="text/plain")
    assert attachment.original_filename == "object_scan.txt"
    loaded = get_object(session, obj.id)
    assert len(loaded.attachments) == 1
    assert list_objects(session, collection_id=collection.id)[0].id == obj.id
    assert list_collections(session)[0].id == collection.id
    update_object(session, loaded, user, {
        "title": "Updated Documented Object",
        "description": "An updated factual description for the same non-existent teaching object.",
        "rights": "CC BY 4.0",
        "object_category": "Cultural Heritage Object",
    })
    assert loaded.title == "Updated Documented Object"
    assert loaded.rights == "CC BY 4.0"
    assert loaded.object_category == "Cultural Heritage Object"
    with pytest.raises(PermissionError):
        update_object(session, loaded, other_user, {"title": "Unauthorised edit"})


def test_museum_object_update_validation(session, user):
    collection = create_collection(session, user, name="Edit Validation Collection",
                                   description="Collection used to validate object edits.")
    obj = create_object(
        session, collection, user, title="Editable Object",
        description="A factual test description that is long enough for validation.",
        object_category="Artifact",
    )
    with pytest.raises(ValidationError):
        update_object(session, obj, user, {"object_category": "Invalid Category"})
    with pytest.raises(ValidationError):
        update_object(session, obj, user, {"title": "x"})


def test_museum_object_validation(session, user):
    collection = create_collection(session, user, name="Validation Collection",
                                   description="Collection for validation tests.")
    with pytest.raises(Exception):
        create_object(
            session, collection, user, title="Short",
            description="too short", object_category="Invalid Category",
        )


def test_knowledge_graph_entities_relationships_and_visibility(session, user):
    repo = make_repository(session, user, title="Graph Source Repository",
                           visibility="Public", published=True)
    site = create_entity(
        session, user, name="Test Archaeological Site",
        entity_type="Archaeological Site",
        description="A test entity, not a real site.",
        repository_id=repo.id, source="Automated test fixture",
    )
    artifact = create_entity(
        session, user, name="Test Pottery Fragment",
        entity_type="Artifact",
        description="A test entity, not a real artifact.",
        repository_id=repo.id, source="Automated test fixture",
    )
    relationship = create_relationship(
        session, user, source_entity_id=artifact.id, target_entity_id=site.id,
        relationship_type="Discovered at",
        description="Test relationship only.",
        source_note="Automated test; not verified.",
    )
    assert relationship.source_entity_id == artifact.id
    assert {item.id for item in list_entities(session)} == {site.id, artifact.id}
    assert {item.id for item in list_relationships(session)} == {relationship.id}
    graph = build_graph(session)
    assert graph.number_of_nodes() == 2
    assert graph.number_of_edges() == 1


def test_private_entities_are_not_publicly_visible(session, user, other_user):
    private_repo = make_repository(session, user, title="Private Graph Repository",
                                   visibility="Private", published=False)
    entity = create_entity(
        session, user, name="Private Test Entity", entity_type="Discovery",
        repository_id=private_repo.id,
    )
    assert entity.id not in {item.id for item in list_entities(session)}


def test_analytics_counts_public_records_and_separates_demo(session, user_factory):
    owner = user_factory("analytics_owner")
    real = make_repository(session, owner, title="Genuine Public Record",
                           visibility="Public", published=True, domain="Botany")
    demo = make_repository(session, owner, title="DEMONSTRATION — Fictional Record",
                           visibility="Public", published=True, domain="Botany", is_demo=True)
    private = make_repository(session, owner, title="Private Excluded Record",
                              visibility="Private", published=False, domain="Botany")
    stats = public_stats(session)
    assert stats["repositories"] == 2
    assert stats["demo_repositories"] == 1
    assert stats["real_repositories"] == 1
    distribution = domain_distribution(session)
    botany = distribution[distribution["domain"] == "Botany"].iloc[0]
    assert botany["real_records"] == 1
    assert botany["demo_records"] == 1
    assert private.id not in {repo.id for repo in [real, demo]}
    assert platform_health(session)["failed_extractions"] == 0
