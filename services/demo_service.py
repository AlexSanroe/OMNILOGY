"""Clearly labelled fictional demonstration content.

Demonstration records are never presented as real discoveries. They are owned
by non-interactive demo accounts with random passwords, open no access to the
application, and can be removed without touching genuine research.
"""
from __future__ import annotations

import io
import secrets

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.authentication import register_user
from core.storage import delete_stored_file
from database.models import (
    Entity,
    EntityRelationship,
    MuseumCollection,
    MuseumObject,
    Organization,
    Repository,
    ResearchDocument,
    User,
)
from services.collaboration_service import accept_answer, add_comment, create_discussion, create_proposal
from services.contribution_service import create_contribution
from services.document_service import upload_document
from services.museum_service import create_collection, create_object
from services.organization_service import create_organization, join_organization
from services.repository_service import create_repository, set_publication_status

DEMO_PREFIX = "DEMONSTRATION — "
DEMO_NOTICE = (
    "DEMONSTRATION DATA — This is a fictional example created to demonstrate OMNILOGY. "
    "It is not a real research finding, museum record or historical claim. Do not cite it."
)


def demo_data_present(session: Session) -> bool:
    return bool(session.scalar(select(func.count()).select_from(Repository).where(
        Repository.is_demo.is_(True), Repository.is_deleted.is_(False))))


def _demo_user(session: Session, username: str, full_name: str, bio: str) -> User:
    password = secrets.token_urlsafe(36) + "Aa1!"
    return register_user(
        session,
        username=username,
        email=f"{username}@example.invalid",
        password=password,
        confirmation=password,
        full_name=f"{full_name} (Demonstration account)",
    )


def _upload_text(session: Session, repo: Repository, owner: User, filename: str, body: str) -> ResearchDocument:
    text = f"{DEMO_NOTICE}\n\n{body.strip()}\n"
    return upload_document(
        session, repo, owner, text.encode("utf-8"),
        filename=filename, mime_type="text/plain", description="Fictional demonstration source document.",
    )


def seed_demo_data(session: Session) -> dict:
    if demo_data_present(session):
        return {"created": False, "message": "Demonstration data is already present."}

    archivist = _demo_user(
        session, "demo_archivist", "Amara Venn",
        "Fictional demonstration account for archaeology and cultural heritage examples.",
    )
    naturalist = _demo_user(
        session, "demo_naturalist", "Ilan Rook",
        "Fictional demonstration account for natural history, botany and zoology examples.",
    )
    historian = _demo_user(
        session, "demo_historian", "Nia Soren",
        "Fictional demonstration account for history, geology and anthropology examples.",
    )

    org_a = create_organization(
        session, archivist,
        name="Meridian Institute of Material Histories (DEMONSTRATION)",
        org_type="Independent Research Group",
        description="Fictional organization used only to demonstrate OMNILOGY organization pages.",
        country="Demonstration",
        website="https://example.invalid/meridian",
        contact_email="demo@example.invalid",
    )
    org_b = create_organization(
        session, naturalist,
        name="Northlight Natural History Circle (DEMONSTRATION)",
        org_type="Natural History Institution",
        description="Fictional natural-history organization for demonstration records.",
        country="Demonstration",
        website="https://example.invalid/northlight",
        contact_email="demo@example.invalid",
    )
    join_organization(session, org_a, historian, role="Collaborator")
    join_organization(session, org_b, historian, role="Collaborator")
    org_a.is_demo = True
    org_b.is_demo = True
    session.flush()

    created_repos: list[Repository] = []

    archaeology = create_repository(
        session, archivist,
        title=DEMO_PREFIX + "Fictional Riverbend Settlement Survey",
        description=(
            "A fictional survey example showing how archaeological field records, stratigraphic "
            "notes and artefact documentation can be organized. No real site or discovery is described."
        ),
        domain="Archaeology",
        subcategory="Archaeological Survey",
        visibility="Public",
        tags=["demonstration", "settlement survey", "stratigraphy", "pottery", "field notes"],
        license="CC BY 4.0",
        location_name="Fictional Riverbend (demonstration only)",
        latitude=10.0,
        longitude=78.0,
        organization_id=org_a.id,
        is_demo=True,
    )
    set_publication_status(session, archaeology, archivist, "Published")
    _upload_text(session, archaeology, archivist, "riverbend_survey_notes.txt", """
Field survey demonstration
--------------------------
This fictional record describes a made-up floodplain survey used to demonstrate file indexing,
stratigraphic notes and provenance fields. The invented 'Riverbend' locality contains three
fictional test units. A dark clay layer overlies a sandy deposit; the sequence is entirely
illustrative and must not be treated as archaeological evidence.

Invented pottery fragments are catalogued as RB-001 to RB-014. Each would normally include
coordinates, context, condition, photograph references and a chain of custody. The fictional
assemblage is included only to test search for pottery, stratigraphy, excavation and context.
""")
    create_contribution(
        session, archaeology, archivist,
        title=DEMO_PREFIX + "Context sheet for illustrative Test Unit B",
        contribution_type="Archaeological Record",
        category="Field Archaeology",
        description=("A fictional context sheet demonstrating structured field documentation. "
                     "It records made-up stratigraphy and artefact counts, not real observations."),
        research_date="Fictional field season",
        sources="Fictional demonstration field notebook.",
        provenance="Created by OMNILOGY demonstration seed; not derived from a real collection.",
        rights_license="CC BY 4.0",
        tags=["demonstration", "context sheet", "pottery", "stratigraphy"],
        is_demo=True,
    )
    created_repos.append(archaeology)

    anthropology = create_repository(
        session, archivist,
        title=DEMO_PREFIX + "Fictional Highland Oral-History Protocol",
        description=("An illustrative anthropology record about ethical oral-history documentation, "
                     "consent and metadata. The community and interviews are fictional."),
        domain="Anthropology",
        subcategory="Oral History",
        visibility="Public",
        tags=["demonstration", "oral history", "ethics", "consent", "ethnography"],
        organization_id=org_a.id,
        is_demo=True,
    )
    set_publication_status(session, anthropology, archivist, "Published")
    _upload_text(session, anthropology, archivist, "oral_history_protocol.txt", """
Fictional oral-history protocol
------------------------------
This demonstration text describes a made-up community partnership. It discusses informed consent,
speaker-controlled access, respectful transcription, anonymization, and the difference between an
oral account and independently verified history. All people, places and interviews in this example
are invented. The protocol demonstrates metadata fields for cultural context and provenance.
""")
    created_repos.append(anthropology)

    paleontology = create_repository(
        session, naturalist,
        title=DEMO_PREFIX + "Fictional Cretaceous Fossil Assemblage Workbook",
        description=("A fictional paleontology workbook illustrating how fossil photographs, field "
                     "numbers, stratigraphic context and preparation notes can be preserved. No real fossils."),
        domain="Paleontology",
        subcategory="Vertebrate Palaeontology",
        visibility="Public",
        tags=["demonstration", "fossil", "taphonomy", "stratigraphy", "fossil preparation"],
        license="CC BY 4.0",
        location_name="Fictional Badlands Locality (demonstration only)",
        latitude=45.0,
        longitude=-105.0,
        organization_id=org_b.id,
        is_demo=True,
    )
    set_publication_status(session, paleontology, naturalist, "Published")
    _upload_text(session, paleontology, naturalist, "fossil_workbook.txt", """
Fictional fossil workbook
-------------------------
This made-up assemblage contains no real specimens. It demonstrates a cataloguing workflow:
specimen number, grid location, sediment description, fossil element, condition, preparation
history, photograph references and repository transfer forms.

Imaginary specimen FP-23 is recorded as an incomplete limb element in a sandstone lens. The
description exists only to demonstrate fossil, taphonomy, stratigraphy and preparation search terms.
""")
    create_contribution(
        session, paleontology, naturalist,
        title=DEMO_PREFIX + "Illustrative fossil preparation log",
        contribution_type="Fossil Documentation",
        category="Fossil Preparation",
        description="Fictional preparation log showing before-and-after documentation fields.",
        sources="Fictional demonstration accession file.",
        provenance="Not a real fossil specimen.",
        tags=["demonstration", "fossil preparation", "laboratory"],
        is_demo=True,
    )
    created_repos.append(paleontology)

    botany = create_repository(
        session, naturalist,
        title=DEMO_PREFIX + "Fictional Alpine Herbarium Plot Survey",
        description=("A fictional botanical survey used to demonstrate plant records, herbarium "
                     "metadata, habitat notes and seasonal observations. No real species abundance data."),
        domain="Botany",
        subcategory="Plant Ecology",
        visibility="Public",
        tags=["demonstration", "herbarium", "alpine plants", "vegetation", "biodiversity"],
        location_name="Fictional Northlight Alpine Plot (demonstration only)",
        latitude=46.5,
        longitude=8.0,
        organization_id=org_b.id,
        is_demo=True,
    )
    set_publication_status(session, botany, naturalist, "Published")
    _upload_text(session, botany, naturalist, "alpine_plot_notes.txt", """
Fictional alpine vegetation plot
--------------------------------
This example describes invented plant observations. It demonstrates recording a herbarium specimen,
plant taxonomy, flowering stage, substrate, slope and estimated cover. All taxa and plots are fictional.

Plot ALPHA-7 contains imaginary cushion plants and a made-up flowering herb. The record exists to
exercise search and classification across botany, plant ecology and biodiversity vocabulary.
""")
    created_repos.append(botany)

    zoology = create_repository(
        session, naturalist,
        title=DEMO_PREFIX + "Fictional Nocturnal Mammal Camera-Trap Observation",
        description=("A fictional wildlife observation demonstrating camera-trap metadata and "
                     "species monitoring. The animal observations are invented."),
        domain="Zoology",
        subcategory="Mammalogy",
        visibility="Public",
        tags=["demonstration", "camera trap", "mammal", "wildlife observation", "habitat"],
        location_name="Fictional Northlight Forest (demonstration only)",
        latitude=47.0,
        longitude=7.5,
        organization_id=org_b.id,
        is_demo=True,
    )
    set_publication_status(session, zoology, naturalist, "Published")
    _upload_text(session, zoology, naturalist, "camera_trap_observation.txt", """
Fictional camera-trap observation
---------------------------------
This is not a real animal observation. It demonstrates fields for camera deployment, time stamps,
species identification confidence, behaviour, habitat and observer notes. Imaginary record CT-2026-04
describes a made-up nocturnal mammal passing a fallen log. The notes exist only to test wildlife,
mammal, camera-trap and habitat retrieval.
""")
    created_repos.append(zoology)

    history = create_repository(
        session, historian,
        title=DEMO_PREFIX + "Fictional Port Archive Correspondence Collection",
        description=("A fictional historical-document collection illustrating cataloguing of letters, "
                     "transcription and provenance. No real archives or historical events are represented."),
        domain="History",
        subcategory="Social History",
        visibility="Public",
        tags=["demonstration", "manuscript", "correspondence", "archives", "transcription"],
        organization_id=org_a.id,
        is_demo=True,
    )
    set_publication_status(session, history, historian, "Published")
    _upload_text(session, history, historian, "fictional_correspondence_catalogue.txt", """
Fictional correspondence catalogue
----------------------------------
This made-up catalogue demonstrates archival metadata. The invented letters describe ordinary
commercial and family matters in a fictional port. Each entry would include a stable identifier,
sender, recipient, place, date, condition, rights, transcription status and provenance.

No real historical person, archive or event is represented. The text is provided only to test
search across historical records, manuscripts, archives and transcription.
""")
    create_contribution(
        session, history, historian,
        title=DEMO_PREFIX + "Catalogue entry for fictional letter P-104",
        contribution_type="Historical Document",
        category="Social History",
        description="Fictional catalogue entry illustrating transcription and provenance fields.",
        research_date="Fictional period",
        sources="Fictional demonstration archive.",
        provenance="Demonstration seed; invented for software testing.",
        is_demo=True,
    )
    created_repos.append(history)

    geology = create_repository(
        session, historian,
        title=DEMO_PREFIX + "Fictional Coastal Stratigraphy Field Record",
        description=("A fictional geology record demonstrating outcrop descriptions, sedimentary "
                     "structures and field measurements. The location and units are invented."),
        domain="Geology",
        subcategory="Stratigraphy",
        visibility="Public",
        tags=["demonstration", "stratigraphy", "sedimentology", "outcrop", "coastal"],
        location_name="Fictional Westhaven Coast (demonstration only)",
        latitude=52.0,
        longitude=-4.0,
        is_demo=True,
    )
    set_publication_status(session, geology, historian, "Published")
    _upload_text(session, geology, historian, "coastal_stratigraphy.txt", """
Fictional coastal outcrop
-------------------------
This made-up field record demonstrates how an outcrop description can be captured. It lists imaginary
sandstone and mudstone units, bedding orientation, grain size, sedimentary structures, and erosion
relationships. Measure ments and unit names are invented. The record must never be treated as a
geological observation.
""")
    created_repos.append(geology)

    # Fictional review workflow, discussion, museum and graph examples.
    proposal = create_proposal(
        session, archaeology, historian,
        title="Add fictional comparative ceramic note",
        description="This fictional proposal demonstrates the review workflow. It suggests adding an illustrative note.",
        proposal_type="Additional Evidence",
        proposed_changes="A made-up comparison note would be reviewed by the repository owner before any change.",
    )
    from services.collaboration_service import review_proposal
    review_proposal(session, proposal, archivist, decision="Comment",
                    comment="Demonstration review only. No scientific claim is accepted or merged automatically.")

    discussion = create_discussion(
        session, historian,
        title="How should fictional survey coordinates be documented?",
        body="This is a demonstration research question about metadata practice, not a scientific question.",
        repository=archaeology, is_question=True,
    )
    answer = add_comment(
        session, discussion, archivist,
        "For the demonstration, coordinates should be clearly labelled as fictional and accompanied by a provenance note.",
    )
    accept_answer(session, discussion, answer, historian)

    collection = create_collection(
        session, archivist,
        name="Fictional Material Histories Teaching Collection (DEMONSTRATION)",
        description="A fictional museum collection created to demonstrate object documentation.",
        organization_id=org_a.id,
    )
    collection.is_demo = True
    try:
        from PIL import Image, ImageDraw
        image = Image.new("RGB", (800, 520), "#1C1C20")
        draw = ImageDraw.Draw(image)
        draw.rectangle((30, 30, 770, 490), outline="#F47721", width=3)
        draw.text((65, 90), "DEMONSTRATION OBJECT", fill="#F47721")
        draw.text((65, 140), "Fictional documentation image", fill="#FFFFFF")
        draw.text((65, 180), "Not a photograph of a real artifact", fill="#A7A7AD")
        draw.ellipse((500, 250, 700, 440), outline="#A7A7AD", width=4)
        draw.line((510, 350, 690, 350), fill="#F47721", width=3)
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        image_bytes = buffer.getvalue()
    except Exception:
        image_bytes = None
    create_object(
        session, collection, archivist,
        title=DEMO_PREFIX + "Fictional incised vessel fragment",
        description=("Completely fictional object record. It demonstrates fields for description, provenance, "
                     "rights and current collection; it does not depict or document a real artifact."),
        object_category="Artifact",
        context="Fictional teaching context.",
        current_repository="Fictional Meridian teaching collection",
        physical_location="Not a real object; no physical location exists.",
        creator_source="Invented by the OMNILOGY demonstration seed.",
        date_provenance="No real date or provenance.",
        rights="CC0 demonstration image.",
        related_repository_id=archaeology.id,
        image_file=image_bytes,
        image_filename="fictional_vessel_demonstration.png" if image_bytes else "",
        image_mime="image/png",
        is_demo=True,
    )
    collection2 = create_collection(
        session, naturalist,
        name="Fictional Natural History Teaching Cabinet (DEMONSTRATION)",
        description="A fictional collection used to demonstrate natural-history object records.",
        organization_id=org_b.id,
    )
    collection2.is_demo = True
    create_object(
        session, collection2, naturalist,
        title=DEMO_PREFIX + "Fictional fossil cast (teaching model)",
        description=("A made-up teaching record for a hypothetical fossil cast. No specimen exists and no "
                     "scientific identification is asserted."),
        object_category="Fossil",
        current_repository="Fictional Northlight teaching cabinet",
        creator_source="Invented demonstration record",
        date_provenance="Fictional",
        rights="CC0",
        related_repository_id=paleontology.id,
        is_demo=True,
    )

    e1 = Entity(name="Fictional Riverbend", entity_type="Archaeological Site",
                description="Fictional demonstration place; not a real archaeological site.",
                repository_id=archaeology.id, source="OMNILOGY demonstration seed",
                created_by=archivist.id, is_demo=True)
    e2 = Entity(name="Fictional RB-001 vessel fragment", entity_type="Artifact",
                description="Invented object used only to demonstrate the knowledge graph.",
                repository_id=archaeology.id, source="OMNILOGY demonstration seed",
                created_by=archivist.id, is_demo=True)
    e3 = Entity(name="Fictional Meridian Institute", entity_type="Organization",
                description="Fictional organization demonstration entity.",
                repository_id=archaeology.id, source="OMNILOGY demonstration seed",
                created_by=archivist.id, is_demo=True)
    session.add_all([e1, e2, e3])
    session.flush()
    session.add_all([
        EntityRelationship(source_entity_id=e2.id, target_entity_id=e1.id,
                           relationship_type="Discovered at",
                           description="Fictional relationship for demonstration only.",
                           source_note="User-proposed demonstration data; not verified.",
                           created_by=archivist.id, is_demo=True),
        EntityRelationship(source_entity_id=e1.id, target_entity_id=e3.id,
                           relationship_type="Associated with",
                           description="Fictional institutional association.",
                           source_note="Demonstration seed; not a real association.",
                           created_by=archivist.id, is_demo=True),
    ])
    session.flush()
    return {
        "created": True,
        "repositories": len(created_repos),
        "message": "Fictional demonstration research loaded and clearly labelled.",
    }


def remove_demo_data(session: Session) -> dict:
    """Remove demo records and their managed files, leaving real records intact."""
    demo_repos = list(session.scalars(select(Repository).where(Repository.is_demo.is_(True))).all())
    file_paths: list[str] = []
    for repo in demo_repos:
        for doc in repo.documents:
            file_paths.append(doc.relative_path)
    demo_objects = list(session.scalars(select(MuseumObject).where(MuseumObject.is_demo.is_(True))).all())
    for obj in demo_objects:
        if obj.image_relative_path:
            file_paths.append(obj.image_relative_path)
        for attachment in obj.attachments:
            file_paths.append(attachment.relative_path)
    demo_collections_orgs = list(session.scalars(select(Organization).where(Organization.is_demo.is_(True))).all())
    # Remove graph links first to satisfy foreign keys.
    demo_entities = list(session.scalars(select(Entity).where(Entity.is_demo.is_(True))).all())
    entity_ids = [entity.id for entity in demo_entities]
    if entity_ids:
        for rel in session.scalars(select(EntityRelationship).where(
                (EntityRelationship.source_entity_id.in_(entity_ids)) |
                (EntityRelationship.target_entity_id.in_(entity_ids)))).all():
            session.delete(rel)
        session.flush()
        for entity in demo_entities:
            session.delete(entity)
    for obj in demo_objects:
        session.delete(obj)
    for collection in session.scalars(select(MuseumCollection).where(
            MuseumCollection.is_demo.is_(True))).all():
        session.delete(collection)
    for repo in demo_repos:
        session.delete(repo)
    session.flush()
    demo_users = list(session.scalars(select(User).where(
        User.username.like("demo_%"),
        User.email.like("%@example.invalid"),
        User.role == "researcher",
    )).all())
    for user in demo_users:
        session.delete(user)
    for org in demo_collections_orgs:
        session.delete(org)
    session.flush()
    for relative_path in file_paths:
        delete_stored_file(relative_path)
    return {"removed_repositories": len(demo_repos), "removed_museum_objects": len(demo_objects),
            "removed_demo_accounts": len(demo_users), "files_removed": len(file_paths)}
