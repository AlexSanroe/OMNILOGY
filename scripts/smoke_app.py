import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from streamlit.testing.v1 import AppTest

at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"))
at.run(timeout=90)
print("exceptions:", [str(item.value) for item in at.exception])
print("errors:", [str(item.value) for item in at.error])
print("titles:", [item.value for item in at.title][:3])
print("markdown count:", len(at.markdown))
print("buttons:", [item.label for item in at.button][:10])
print("text inputs:", [item.label for item in at.text_input][:10])
