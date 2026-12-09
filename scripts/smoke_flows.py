import os
import shutil
import tempfile
from pathlib import Path
import sys

root = Path(__file__).resolve().parent.parent
temp_dir = Path(tempfile.mkdtemp(prefix="omnology_apptest_"))
os.environ["OMNILOGY_DATA_DIR"] = str(temp_dir)
sys.path.insert(0, str(root))

from streamlit.testing.v1 import AppTest

app = str(root / "app.py")
at = AppTest.from_file(app)
at.run(timeout=90)
print("first run buttons:", [b.label for b in at.button])
at.text_input[0].set_value("curator")
at.text_input[1].set_value("Test Curator")
at.text_input[2].set_value("curator@example.org")
at.text_input[3].set_value("Str0ng!Password#2026")
at.text_input[4].set_value("Str0ng!Password#2026")
# Leave demonstration load checked.
at.button[0].click()
at.run(timeout=180)
print("after create exceptions:", [str(e.value) for e in at.exception])
print("after create errors:", [str(e.value) for e in at.error])
print("after create success:", [str(s.value) for s in at.success][:3])
print("buttons sample:", [b.label for b in at.button][:12])
print("markdown sample:", [m.value[:90] for m in at.markdown][:8])

for page in ["explore", "repositories", "contributions", "museum", "knowledge", "discussions", "organizations", "researchers", "assistant", "analytics", "settings", "dashboard"]:
    at.query_params["page"] = page
    at.query_params.pop("repo", None)
    at.query_params.pop("discussion", None)
    at.query_params.pop("org", None)
    at.query_params.pop("username", None)
    at.query_params.pop("object", None)
    at.run(timeout=120)
    errors = [str(e.value) for e in at.exception]
    print(page, "exceptions:", errors[:2])

shutil.rmtree(temp_dir, ignore_errors=True)
