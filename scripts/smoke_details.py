import os
import shutil
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
temp_dir = Path(tempfile.mkdtemp(prefix="omnology_detail_"))
os.environ["OMNILOGY_DATA_DIR"] = str(temp_dir)
sys.path.insert(0, str(root))

from core.authentication import create_first_administrator
from database.connection import SessionLocal
from database.initialization import init_db
from services.demo_service import seed_demo_data
from services.museum_service import add_attachment
from database.models import Repository, ResearchContribution, MuseumObject, Discussion, Organization, User

init_db()
with SessionLocal() as session:
    admin = create_first_administrator(
        session, username="curator", email="curator@example.org",
        password="Str0ng!Password#2026", confirmation="Str0ng!Password#2026",
        full_name="Test Curator",
    )
    session.commit()
    admin_id = admin.id
    print(seed_demo_data(session))
    session.commit()
    repo_id = session.query(Repository).filter(Repository.is_demo.is_(True)).first().id
    contribution_id = session.query(ResearchContribution).filter(ResearchContribution.is_demo.is_(True)).first().id
    object_id = session.query(MuseumObject).filter(MuseumObject.is_demo.is_(True)).first().id
    discussion_id = session.query(Discussion).first().id
    org_id = session.query(Organization).filter(Organization.is_demo.is_(True)).first().id
    demo_user = session.query(User).filter(User.username.like("demo_%")).first().username
    obj = session.get(MuseumObject, object_id)
    add_attachment(session, obj, admin, b"smoke-test attachment bytes",
                   filename="smoke-attachment.txt", mime_type="text/plain")
    session.commit()

from streamlit.testing.v1 import AppTest

at = AppTest.from_file(str(root / "app.py"))
at.session_state["auth_user_id"] = admin_id
at.session_state["auth_username"] = "curator"
at.session_state["auth_role"] = "administrator"
at.run(timeout=120)

cases = [
    ("repository", {"repo": repo_id}),
    ("contribution", {"contribution": contribution_id}),
    ("museum", {"object": object_id}),
    ("discussion", {"discussion": discussion_id}),
    ("organization", {"org": org_id}),
    ("researcher", {"username": demo_user}),
    ("settings", {}),
]
failures: list[str] = []
for page, params in cases:
    at.query_params.clear()
    at.query_params["page"] = page
    for key, value in params.items():
        at.query_params[key] = value
    at.run(timeout=180)
    exceptions = [str(e.value) for e in at.exception]
    errors = [str(e.value) for e in at.error]
    if exceptions or errors:
        failures.append(f"{page}: exceptions={exceptions[:3]} errors={errors[:3]}")
    print(page, "exceptions:", exceptions[:3], "errors:", errors[:3])

shutil.rmtree(temp_dir, ignore_errors=True)
if failures:
    raise SystemExit("DETAIL SMOKE FAILED\n" + "\n".join(failures))
print("DETAIL SMOKE PASSED:", len(cases), "routes")
