"""UI-driven end-to-end verification for OMNILOGY using an isolated temporary data directory.

Every mutation below is performed through Streamlit widgets. The database is read back only to
confirm that the UI action persisted the expected record. The real data directory is never used.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
temp_dir = Path(tempfile.mkdtemp(prefix="omnology_e2e_ui_"))
os.environ["OMNILOGY_DATA_DIR"] = str(temp_dir)
os.environ["OMNILOGY_ENV"] = "test"
sys.path.insert(0, str(root))
print("TEMP", temp_dir)

from io import BytesIO  # noqa: E402

from PIL import Image  # noqa: E402
from sqlalchemy import func, select  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

from config.settings import settings  # noqa: E402
from database.connection import SessionLocal  # noqa: E402
from database.models import (  # noqa: E402
    Bookmark,
    ContentReport,
    ContributionProposal,
    Discussion,
    DiscussionComment,
    Fork,
    MuseumAttachment,
    MuseumCollection,
    MuseumObject,
    Organization,
    OrganizationMember,
    Repository,
    ResearchContribution,
    ResearchDocument,
    ResearchLocation,
    RepositoryCollaborator,
    Revision,
    User,
    UserProfile,
)
from services.demo_service import demo_data_present  # noqa: E402
from services.knowledge_graph_service import list_entities, list_relationships  # noqa: E402
from services.notification_service import unread_count  # noqa: E402

ADMIN = "curator"
ADMIN_PASSWORD = "Str0ng!Password#2026"
SECOND = "field_researcher"
SECOND_PASSWORD = "An0ther!Password#2026"
PNG_BUFFER = BytesIO()
Image.new("RGB", (64, 64), "#F47721").save(PNG_BUFFER, format="PNG")
PNG = PNG_BUFFER.getvalue()

at = AppTest.from_file(str(root / "app.py"))
checks: list[str] = []


def check(name: str) -> None:
    if at.exception:
        raise AssertionError(f"{name}: exceptions {[str(e.value) for e in at.exception]}")
    if at.error:
        raise AssertionError(f"{name}: errors {[str(e.value) for e in at.error]}")
    checks.append(name)
    print("OK", name)


def run(timeout: int = 300) -> None:
    at.run(timeout=timeout)


def widget(collection, label: str):
    return next(item for item in collection if item.label == label)


def set_input(label: str, value: str):
    widget(at.text_input, label).set_value(value)


def set_area(label: str, value: str):
    widget(at.text_area, label).set_value(value)


def click(label: str):
    widget(at.button, label).click()


def click_key(key: str):
    at.button(key).click()


def goto(page: str, **params) -> None:
    at.query_params.clear()
    at.query_params["page"] = page
    for key, value in params.items():
        at.query_params[key] = str(value)
    run()


def current_repo_id() -> int:
    value = at.query_params.get("repo")
    if isinstance(value, list):
        value = value[0] if value else None
    return int(value)


def sign_out() -> None:
    click_key("menu_logout")
    run()
    assert at.text_input("landing_identity"), "Expected the landing sign-in form after logout"
    check("sign out")


def sign_in(username: str, password: str) -> None:
    at.text_input("landing_identity").set_value(username)
    at.text_input("landing_password").set_value(password)
    click("Sign in")
    run()
    assert at.session_state["auth_username"] == username
    check(f"sign in {username}")


def create_repository(title: str, description: str, tags: str) -> int:
    at.query_params.clear()
    at.query_params["page"] = "repositories"
    at.query_params["create"] = "1"
    run()
    set_input("Repository title", title)
    set_area("Description", description)
    set_input("Tags", tags)
    widget(at.checkbox, "Publish to public discovery now").check()
    click("Create repository")
    run(360)
    repo_id = current_repo_id()
    with SessionLocal() as session:
        repo = session.get(Repository, repo_id)
        assert repo and repo.title == title
        assert repo.visibility == "Public" and repo.publication_status == "Published"
    check(f"create repository {title}")
    return repo_id


# ---------------------------------------------------------------------------
# 1. First-run administrator
# ---------------------------------------------------------------------------
run(180)
assert any(button.label == "Create administrator and open OMNILOGY" for button in at.button)
at.text_input[0].set_value(ADMIN)
at.text_input[1].set_value("Test Curator")
at.text_input[2].set_value("curator@example.org")
at.text_input[3].set_value(ADMIN_PASSWORD)
at.text_input[4].set_value(ADMIN_PASSWORD)
at.checkbox[0].uncheck()
click("Create administrator and open OMNILOGY")
run(360)
assert at.session_state["auth_username"] == ADMIN
check("first-run administrator setup")

with SessionLocal() as session:
    admin_id = session.scalar(select(User.id).where(User.username == ADMIN))

# ---------------------------------------------------------------------------
# 2. Two public repositories
# ---------------------------------------------------------------------------
REPO = create_repository(
    "E2E Stratigraphy and Ceramic Exchange",
    "End-to-end test repository documenting ceramic sequences, stratigraphy and exchange.",
    "stratigraphy, ceramics, exchange",
)
REPO_TWO = create_repository(
    "E2E Ceramic Provenance Survey",
    "A second public record used strictly to exercise comparison and discovery workflows.",
    "ceramics, provenance, survey",
)
goto("repository", repo=REPO)
click_key("repo_bookmark")
run(360)
with SessionLocal() as session:
    assert session.scalar(select(func.count()).select_from(Bookmark).where(
        Bookmark.user_id == admin_id, Bookmark.repository_id == REPO)) == 1
click_key("repo_bookmark")
run(360)
with SessionLocal() as session:
    assert session.scalar(select(func.count()).select_from(Bookmark).where(
        Bookmark.user_id == admin_id, Bookmark.repository_id == REPO)) == 0
check("repository bookmark toggle")

# ---------------------------------------------------------------------------
# 3. Contribution record plus review status
# ---------------------------------------------------------------------------
set_input("Contribution title", "Ceramic sherd assemblage A")
set_area("Description", "A documented assemblage of decorated ceramic sherds from a stratified context.")
set_area("Sources & references", "Field catalogue 2026, trench 4.")
set_area("Provenance", "Surface collection with recorded stratigraphic context.")
widget(at.radio, "Contribution visibility").set_value("Public")
click("Add contribution")
run(360)
with SessionLocal() as session:
    contribution = session.scalar(select(ResearchContribution).where(
        ResearchContribution.repository_id == REPO,
        ResearchContribution.title == "Ceramic sherd assemblage A",
    ))
    assert contribution is not None
    contribution_id = contribution.id
at.selectbox(f"contrib_status_{contribution_id}").set_value("Editor Verified")
click_key(f"contrib_status_btn_{contribution_id}")
run(360)
with SessionLocal() as session:
    assert session.get(ResearchContribution, contribution_id).review_status == "Editor Verified"
check("contribution create and review status")

goto("contribution", contribution=contribution_id)
assert any("Ceramic sherd assemblage A" in item.value for item in at.markdown)
check("public contribution detail")

# ---------------------------------------------------------------------------
# 4. Document upload, extraction, replacement, integrity, retirement
# ---------------------------------------------------------------------------
goto("repository", repo=REPO)
widget(at.file_uploader, "Research files").set_value([
    ("field-notes.txt", b"Stratigraphy notes: layer 3 contained decorated ceramic sherds and charcoal.", "text/plain")
])
set_input("Short description (applied to each file)", "Field notes supporting the ceramic assemblage.")
click("Upload and extract text")
run(420)
with SessionLocal() as session:
    doc = session.scalar(select(ResearchDocument).where(
        ResearchDocument.repository_id == REPO,
        ResearchDocument.original_filename == "field-notes.txt",
        ResearchDocument.is_current.is_(True),
    ))
    assert doc is not None and doc.extraction is not None
    assert "charcoal" in (doc.extraction.text or "")
    doc_id = doc.id
click_key(f"verify_hash_{doc_id}")
run()
assert any("matches the recorded hash" in item.value for item in at.info)
check("document upload, extraction and hash verification")

widget_file = at.file_uploader(f"replace_file_{doc_id}")
widget_file.set_value(("field-notes-v2.txt", b"Layer 3 contained an amphora stamp, charcoal and decorated ceramic sherds.", "text/plain"))
at.text_input(f"replace_note_{doc_id}").set_value("Corrected transcription of the field notes")
click_key(f"replace_btn_{doc_id}")
run(420)
with SessionLocal() as session:
    current = session.scalar(select(ResearchDocument).where(
        ResearchDocument.repository_id == REPO,
        ResearchDocument.is_current.is_(True),
        ResearchDocument.extension == "txt",
    ))
    assert current is not None and current.version_number == 2
    previous = session.scalar(select(ResearchDocument).where(
        ResearchDocument.repository_id == REPO,
        ResearchDocument.original_filename == "field-notes.txt",
    ))
    assert previous is not None and previous.is_current is False
    replaced_doc_id = current.id
at.checkbox(f"preview_toggle_{replaced_doc_id}").check()
run(360)
assert any("not available for this file type" in item.value for item in at.info)
check("document replacement preserves prior version")

widget(at.file_uploader, "Research files").set_value([
    ("retire-me.txt", b"Temporary field note intended to be retired during the verification run.", "text/plain")
])
click("Upload and extract text")
run(420)
with SessionLocal() as session:
    retire_doc = session.scalar(select(ResearchDocument).where(
        ResearchDocument.repository_id == REPO,
        ResearchDocument.original_filename == "retire-me.txt",
        ResearchDocument.is_current.is_(True),
    ))
    assert retire_doc is not None
    retire_id = retire_doc.id
at.checkbox(f"retire_confirm_{retire_id}").check()
run()
click_key(f"retire_btn_{retire_id}")
run(360)
with SessionLocal() as session:
    assert session.get(ResearchDocument, retire_id).is_current is False
check("document retirement")

# ---------------------------------------------------------------------------
# 5. Locations (including valid zero coordinates)
# ---------------------------------------------------------------------------
goto("repository", repo=REPO)
set_input("Location name", "E2E Trench 4")
set_input("Brief context", "Documented test location at the equator and prime meridian.")
at.number_input(f"loc_lat_{REPO}").set_value(0.0)
at.number_input(f"loc_lon_{REPO}").set_value(0.0)
click("Add location")
run(360)
with SessionLocal() as session:
    location = session.scalar(select(ResearchLocation).where(
        ResearchLocation.repository_id == REPO, ResearchLocation.name == "E2E Trench 4"))
    assert location is not None and location.latitude == 0.0 and location.longitude == 0.0
check("research location with zero coordinates")

# ---------------------------------------------------------------------------
# 6. Revision restore creates a new revision
# ---------------------------------------------------------------------------
with SessionLocal() as session:
    before_revisions = int(session.scalar(select(func.count()).select_from(Revision).where(
        Revision.repository_id == REPO)) or 0)
    newest = session.scalar(select(Revision).where(
        Revision.repository_id == REPO).order_by(Revision.version_number.desc()))
    newest_id = newest.id
click_key(f"restore_{newest_id}")
run(360)
with SessionLocal() as session:
    after_revisions = int(session.scalar(select(func.count()).select_from(Revision).where(
        Revision.repository_id == REPO)) or 0)
    assert after_revisions == before_revisions + 1
check("revision restore appends history")

# ---------------------------------------------------------------------------
# 7. Fork
# ---------------------------------------------------------------------------
goto("repository", repo=REPO)
set_input("Fork title", "E2E Fork of Stratigraphy Research")
click("Create independent fork")
run(420)
fork_id = current_repo_id()
assert fork_id != REPO
with SessionLocal() as session:
    fork = session.scalar(select(Fork).where(Fork.forked_repository_id == fork_id))
    assert fork is not None and fork.original_repository_id == REPO
    fork_repo = session.get(Repository, fork_id)
    assert fork_repo.visibility == "Private" and fork_repo.publication_status == "Draft"
    original_docs = int(session.scalar(select(func.count()).select_from(ResearchDocument).where(
        ResearchDocument.repository_id == REPO, ResearchDocument.is_current.is_(True))) or 0)
    fork_docs = int(session.scalar(select(func.count()).select_from(ResearchDocument).where(
        ResearchDocument.repository_id == fork_id, ResearchDocument.is_current.is_(True))) or 0)
    assert fork_docs == original_docs
check("fork creates private draft with copied documents")

# ---------------------------------------------------------------------------
# 8. Search, comparison and assistant
# ---------------------------------------------------------------------------
goto("explore")
set_input("Search terms", "amphora stamp")
click("Search network")
run(360)
assert any("E2E Stratigraphy and Ceramic Exchange" in item.value for item in at.markdown)
check("public search finds extracted document text")

at.multiselect("compare_selection").set_value([REPO, REPO_TWO])
click_key("compare_button")
run(360)
assert len(at.dataframe) >= 1
assert any("shared vocabulary" in item.value.lower() or "not proof" in item.value.lower()
           for item in at.warning)
check("side-by-side comparison")

goto("assistant")
set_area("Your question", "What was found in layer 3 with the amphora stamp?")
click("Retrieve passages")
run(420)
assert any("amphora" in item.value.lower() for item in at.markdown)
assert any("Source passages" in item.value for item in at.markdown)
check("local extractive assistant")

# ---------------------------------------------------------------------------
# 9. Repository settings, publication lifecycle and soft deletion
# ---------------------------------------------------------------------------
goto("repository", repo=REPO)
assert any("Automated domain analysis" in item.value for item in at.markdown)
assert any("Supporting terms:" in item.value for item in at.markdown)
check("classification evidence panel renders")

goto("repository", repo=REPO_TWO)
set_input("Title", "E2E Ceramic Provenance Survey Updated")
[item for item in at.text_area if item.label == "Description"][-1].set_value(
    "Updated description used solely to verify repository metadata revisions.")
set_input("Change description", "E2E metadata update")
click("Save metadata and record revision")
run(420)
with SessionLocal() as session:
    updated = session.get(Repository, REPO_TWO)
    assert updated.title == "E2E Ceramic Provenance Survey Updated"
    assert "verify repository metadata revisions" in updated.description
click_key("pub_toggle")
run(360)
with SessionLocal() as session:
    assert session.get(Repository, REPO_TWO).publication_status == "Draft"
click_key("pub_toggle")
run(360)
with SessionLocal() as session:
    assert session.get(Repository, REPO_TWO).publication_status == "Published"
click_key("vis_toggle")
run(360)
with SessionLocal() as session:
    private_repo = session.get(Repository, REPO_TWO)
    assert private_repo.visibility == "Private" and private_repo.publication_status == "Draft"
click_key("vis_toggle")
run(360)
click_key("pub_toggle")
run(360)
with SessionLocal() as session:
    restored_repo = session.get(Repository, REPO_TWO)
    assert restored_repo.visibility == "Public" and restored_repo.publication_status == "Published"
check("repository metadata, publication and visibility controls")

DISPOSABLE = create_repository(
    "E2E Disposable Lifecycle Record",
    "A temporary public record used only to verify archiving and soft deletion workflows.",
    "lifecycle, temporary",
)
goto("repository", repo=DISPOSABLE)
click_key("archive_repo")
run(360)
with SessionLocal() as session:
    assert session.get(Repository, DISPOSABLE).publication_status == "Archived"
click("Publish to discovery")
run(360)
with SessionLocal() as session:
    assert session.get(Repository, DISPOSABLE).publication_status == "Published"
set_input("Type the exact title to confirm: E2E Disposable Lifecycle Record",
          "E2E Disposable Lifecycle Record")
click("Move repository to deleted state")
run(420)
with SessionLocal() as session:
    assert session.get(Repository, DISPOSABLE).is_deleted is True
check("repository archive, republish and soft deletion")

# ---------------------------------------------------------------------------
# 10. Museum collection, object, edit and media
# ---------------------------------------------------------------------------
goto("museum")
set_input("Collection name", "E2E Teaching Collection")
set_area("Collection scope", "A clearly labelled test collection used to verify museum workflows.")
click("Create collection")
run(360)
with SessionLocal() as session:
    collection = session.scalar(select(MuseumCollection).where(
        MuseumCollection.name == "E2E Teaching Collection"))
    assert collection is not None
    collection_id = collection.id
set_input("Object / record name", "E2E Documented Amphora Stamp")
set_area("Factual description", "A test record describing a stamped amphora handle fragment in a teaching context.")
set_area("Context and provenance notes", "Created solely for automated verification; no real object is represented.")
set_input("Current repository", "OMNILOGY test collection")
set_input("Physical location", "Digital reference only")
set_input("Rights statement", "CC0")
set_input("Creator / source", "Automated verification fixture")
set_input("Date or provenance period", "Contemporary test record")
widget(at.file_uploader, "Object image").set_value(("object.png", PNG, "image/png"))
click("Document object")
run(420)
with SessionLocal() as session:
    obj = session.scalar(select(MuseumObject).where(
        MuseumObject.title == "E2E Documented Amphora Stamp"))
    assert obj is not None and obj.image_relative_path
    object_id = obj.id
goto("museum", object=object_id)
set_input("Object / record name", "E2E Updated Amphora Stamp")
set_area("Factual description", "An updated test record describing a stamped amphora handle fragment.")
click("Save object record")
run(360)
with SessionLocal() as session:
    assert session.get(MuseumObject, object_id).title == "E2E Updated Amphora Stamp"
at.file_uploader(f"museum_attach_file_{object_id}").set_value(
    ("object-scan.txt", b"Museum scan test bytes for the documented object.", "text/plain"))
click("Attach file")
run(360)
with SessionLocal() as session:
    assert int(session.scalar(select(func.count()).select_from(MuseumAttachment).where(
        MuseumAttachment.museum_object_id == object_id)) or 0) == 1
goto("museum")
set_input("Search museum objects", "Updated Amphora")
run(360)
assert any("E2E Updated Amphora Stamp" in item.value for item in at.markdown)
at.selectbox("museum_category").set_value("Artifact")
run(360)
assert any("E2E Updated Amphora Stamp" in item.value for item in at.markdown)
check("museum collection, object, edit, attachment and search")

# ---------------------------------------------------------------------------
# 10. Knowledge graph on an empty installation
# ---------------------------------------------------------------------------
goto("knowledge")
set_input("Entity name", "E2E Test Archaeological Site")
set_area("Description", "A test entity used to verify graph creation; not a real site.")
set_input("Source note", "Automated verification fixture")
click("Propose entity")
run(360)
set_input("Entity name", "E2E Test Pottery Fragment")
set_area("Description", "A second test entity used to verify relationships; not a real artifact.")
set_input("Source note", "Automated verification fixture")
click("Propose entity")
run(360)
set_area("Description", "A test relationship between two fictional verification entities.")
set_input("Source note", "Automated verification fixture; not a verified connection")
click("Propose relationship")
run(360)
with SessionLocal() as session:
    assert len(list_entities(session)) == 2
    assert len(list_relationships(session)) == 1
check("knowledge graph entity and relationship creation")

# ---------------------------------------------------------------------------
# 11. Organisation, profile and public profile
# ---------------------------------------------------------------------------
goto("organizations")
set_input("Organization name", "E2E Institute of Ceramic Studies")
set_input("Country / region", "Test region")
set_input("Website", "https://example.org/e2e-institute")
set_input("Contact email", "institute@example.org")
set_area("Description", "A test organisation created to verify institutional membership workflows.")
click("Create organization")
run(420)
org_id = int(at.query_params["org"])
with SessionLocal() as session:
    org = session.get(Organization, org_id)
    assert org is not None and org.name == "E2E Institute of Ceramic Studies"
    assert session.scalar(select(func.count()).select_from(OrganizationMember).where(
        OrganizationMember.organization_id == org_id,
        OrganizationMember.user_id == admin_id)) == 1
check("organization creation with founder membership")

goto("settings")
widget(at.file_uploader, "Profile picture").set_value(("avatar.png", PNG, "image/png"))
click_key("avatar_upload_btn")
run(360)
check("avatar upload")
set_input("Display name", "Curator of E2E Studies")
set_area("Biography", "Local verification profile describing ceramic stratigraphy and open research practice.")
set_area("Research interests", "ceramic chronology, stratigraphy, reproducible research")
set_input("Website", "https://example.org/curator")
set_input("ORCID", "0000-0002-1825-0097")
set_input("Location", "Test region")
click("Save profile")
run(360)
with SessionLocal() as session:
    profile = session.get(UserProfile, admin_id)
    assert profile.full_name == "Curator of E2E Studies"
    assert profile.orcid == "0000-0002-1825-0097"
    assert profile.avatar_path
check("profile update and avatar upload")

goto("researcher", username=ADMIN)
assert any("Curator of E2E Studies" in item.value for item in at.markdown)
check("public researcher profile")

# ---------------------------------------------------------------------------
# 12. Remaining public pages render
# ---------------------------------------------------------------------------
for page in ("repositories", "contributions", "museum", "knowledge", "discussions",
             "organizations", "researchers", "analytics", "assistant"):
    goto(page)
    if page == "knowledge":
        with SessionLocal() as session:
            assert list_entities(session)
    check(f"page renders: {page}")

# ---------------------------------------------------------------------------
# 13. Second researcher: registration, organisation, proposal, discussion
# ---------------------------------------------------------------------------
sign_out()
at.text_input("reg_username").set_value(SECOND)
at.text_input("reg_email").set_value("field_researcher@example.org")
at.text_input("reg_full_name").set_value("Field Researcher")
at.text_input("reg_password").set_value(SECOND_PASSWORD)
at.text_input("reg_confirm").set_value(SECOND_PASSWORD)
at.checkbox("reg_accept").check()
click("Create researcher account")
run(420)
assert at.session_state["auth_username"] == SECOND
with SessionLocal() as session:
    second_id = session.scalar(select(User.id).where(User.username == SECOND))
check("second researcher registration")

goto("organization", org=org_id)
click_key(f"join_org_{org_id}")
run(360)
with SessionLocal() as session:
    assert session.scalar(select(func.count()).select_from(OrganizationMember).where(
        OrganizationMember.organization_id == org_id,
        OrganizationMember.user_id == second_id)) == 1
check("second researcher joins organization")

goto("settings")
widget(at.selectbox, "Primary affiliation").set_value(org_id)
click("Save profile")
run(360)
with SessionLocal() as session:
    assert session.get(UserProfile, second_id).organization_id == org_id
check("profile affiliation")

goto("repository", repo=REPO)
set_input("Proposal title", "E2E Proposed comparative reference")
set_area("What are you proposing?", "A comparative ceramic reference that may support the existing sequence.")
set_area("Proposed changes or evidence details", "Please review the additional reference before any research change.")
click("Submit proposal for review")
run(360)
with SessionLocal() as session:
    proposal = session.scalar(select(ContributionProposal).where(
        ContributionProposal.repository_id == REPO,
        ContributionProposal.contributor_id == second_id))
    assert proposal is not None
    proposal_id = proposal.id
check("community proposal submission")

set_input("Discussion title", "E2E how should amphora stamps be dated?")
set_area("Context or question", "A test research question about documenting and dating amphora stamps.")
widget(at.checkbox, "This is a research question with an acceptable answer").check()
click("Post discussion")
run(420)
discussion_id = int(at.query_params["discussion"])
with SessionLocal() as session:
    discussion = session.get(Discussion, discussion_id)
    assert discussion.author_id == second_id and discussion.is_question
check("research question discussion")

sign_out()

# ---------------------------------------------------------------------------
# 14. Owner review, reply, accepted answer and locking
# ---------------------------------------------------------------------------
sign_in(ADMIN, ADMIN_PASSWORD)
with SessionLocal() as session:
    assert unread_count(session, admin_id) >= 1
click_key("notif_read_all")
run(360)
with SessionLocal() as session:
    assert unread_count(session, admin_id) == 0
check("notification inbox and mark-all-read")

goto("repository", repo=REPO)
at.selectbox(f"decision_{proposal_id}").set_value("Accept")
at.text_area(f"review_comment_{proposal_id}").set_value(
    "Accepted as a review record; any research change will be made separately with a new revision.")
click("Record review")
run(360)
with SessionLocal() as session:
    assert session.get(ContributionProposal, proposal_id).status == "Accepted"
check("proposal review decision")

goto("discussion", discussion=discussion_id)
set_area("Your reply", "Stamps should be recorded with context, fabric and any associated datable material.")
click("Post reply")
run(360)
with SessionLocal() as session:
    reply = session.scalar(select(DiscussionComment).where(
        DiscussionComment.discussion_id == discussion_id).order_by(DiscussionComment.id))
    assert reply is not None
    reply_id = reply.id
click_key(f"accept_{reply_id}")
run(360)
with SessionLocal() as session:
    assert session.get(Discussion, discussion_id).status == "Answered"
    assert session.get(DiscussionComment, reply_id).is_accepted is True
check("discussion reply and accepted answer")

click_key(f"lock_discussion_{discussion_id}")
run(360)
with SessionLocal() as session:
    assert session.get(Discussion, discussion_id).is_locked is True
click_key(f"lock_discussion_{discussion_id}")
run(360)
with SessionLocal() as session:
    assert session.get(Discussion, discussion_id).is_locked is False
check("discussion lock and unlock")

goto("repository", repo=REPO)
set_input("Discussion title", "E2E repository-scoped stratigraphy question")
set_area("Context or question", "Should the trench 4 sequence be treated as a single phase or two phases?")
widget(at.checkbox, "This is a research question with an acceptable answer").check()
click("Post discussion")
run(420)
scoped_discussion_id = int(at.query_params["discussion"])
with SessionLocal() as session:
    scoped = session.get(Discussion, scoped_discussion_id)
    assert scoped.repository_id == REPO and scoped.is_question
check("repository-scoped discussion creation")

goto("repository", repo=REPO_TWO)
set_input("Collaborator username or email", SECOND)
set_input("Collaboration role", "Contributor")
click("Add collaborator")
run(360)
with SessionLocal() as session:
    collaborator = session.scalar(select(RepositoryCollaborator).where(
        RepositoryCollaborator.repository_id == REPO_TWO,
        RepositoryCollaborator.user_id == second_id))
    assert collaborator is not None
    collaborator_id = collaborator.id
check("collaborator added through owner settings")

sign_out()

# ---------------------------------------------------------------------------
# 15. Report a comment, then moderator resolution
# ---------------------------------------------------------------------------
sign_in(SECOND, SECOND_PASSWORD)
goto("repository", repo=REPO_TWO)
assert at.text_input(f"contrib_tags_{REPO_TWO}")
set_input("Contribution title", "E2E collaborator contribution")
set_area("Description", "A contribution added by a collaborator to verify delegated editing access.")
set_area("Sources & references", "Automated verification fixture.")
set_area("Provenance", "Collaborator test record.")
click("Add contribution")
run(420)
with SessionLocal() as session:
    delegated = session.scalar(select(ResearchContribution).where(
        ResearchContribution.repository_id == REPO_TWO,
        ResearchContribution.title == "E2E collaborator contribution"))
    assert delegated is not None and delegated.contributor_id == second_id
check("collaborator can add research content")
goto("discussion", discussion=discussion_id)
at.selectbox(f"report_reason_{reply_id}").set_value("Misinformation concern")
at.text_area(f"report_details_{reply_id}").set_value("Automated verification report requiring moderator review.")
click("Submit report")
run(360)
with SessionLocal() as session:
    report = session.scalar(select(ContentReport).where(
        ContentReport.reporter_id == second_id,
        ContentReport.entity_type == "comment",
        ContentReport.entity_id == reply_id))
    assert report is not None
    report_id = report.id
check("content report submission")
sign_out()

sign_in(ADMIN, ADMIN_PASSWORD)
goto("settings")
click_key(f"resolve_{report_id}")
run(360)
with SessionLocal() as session:
    assert session.get(ContentReport, report_id).status == "Resolved"
check("moderation report resolution")

# ---------------------------------------------------------------------------
# 16. User administration, backup and demo lifecycle
# ---------------------------------------------------------------------------
at.selectbox(f"role_{second_id}").set_value("contributor")
click_key(f"role_save_{second_id}")
run(360)
with SessionLocal() as session:
    assert session.get(User, second_id).role == "contributor"
click_key(f"active_{second_id}")
run(360)
with SessionLocal() as session:
    assert session.get(User, second_id).is_active is False
click_key(f"active_{second_id}")
run(360)
with SessionLocal() as session:
    assert session.get(User, second_id).is_active is True
check("user role and account status administration")

goto("repository", repo=REPO_TWO)
click_key(f"remove_collab_{collaborator_id}")
run(360)
with SessionLocal() as session:
    assert session.scalar(select(RepositoryCollaborator).where(
        RepositoryCollaborator.id == collaborator_id)) is None
check("collaborator removal")
goto("settings")

click_key("create_backup_btn")
run(300)
backups = list(settings.backup_dir.glob("*.zip"))
assert backups, "Expected a backup ZIP in the managed backup directory"
check("backup creation")

click_key("load_demo_btn")
run(420)
with SessionLocal() as session:
    assert demo_data_present(session) is True
widget(at.checkbox, "I understand that demonstration records and demo account files will be removed.").check()
click("Remove demonstration data")
run(420)
with SessionLocal() as session:
    assert demo_data_present(session) is False
    assert session.get(Repository, REPO) is not None
    assert session.get(MuseumObject, object_id) is not None
check("demonstration data load and removal preserves genuine records")

# ---------------------------------------------------------------------------
# 17. Password change and re-authentication
# ---------------------------------------------------------------------------
goto("settings")
set_input("Current password", ADMIN_PASSWORD)
set_input("New password", "N3w!Curator#Password#2026")
set_input("Confirm new password", "N3w!Curator#Password#2026")
click("Change password")
run(360)
check("password change form")
sign_out()
sign_in(ADMIN, "N3w!Curator#Password#2026")
check("sign in with changed password")

# ---------------------------------------------------------------------------
# 18. Visitor isolation
# ---------------------------------------------------------------------------
sign_out()
click_key("landing_guest")
run(360)
goto("repository", repo=REPO)
assert any("E2E Stratigraphy and Ceramic Exchange" in item.value for item in at.markdown)
goto("repository", repo=fork_id)
assert any("not available" in item.value for item in at.markdown)
goto("settings")
assert any("Sign in" in item.value for item in at.warning)
check("visitor public access and private fork isolation")

print("\nE2E UI CHECKS PASSED:", len(checks))
for name in checks:
    print(" -", name)
