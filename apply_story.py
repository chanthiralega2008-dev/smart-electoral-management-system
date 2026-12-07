"""Run once from the project root:  python apply_story.py
Adds the page  /experience/  (name: story)  to voting/urls.py. A .bak copy is saved."""
import shutil
import sys
from pathlib import Path

path = Path(__file__).resolve().parent / "voting" / "urls.py"
if not path.exists():
    print("FAILED: voting/urls.py not found")
    sys.exit(1)
text = path.read_text(encoding="utf-8")
if "experience/" in text:
    print("skip   urls.py (already patched)")
    sys.exit(0)
marker = "urlpatterns = ["
if marker not in text:
    print("FAILED: 'urlpatterns = [' not found in urls.py - send this message to Claude")
    sys.exit(1)
shutil.copy(path, str(path) + ".bak")
text = "from django.views.generic import TemplateView\n" + text
text = text.replace(
    marker,
    marker + '\n    path("experience/", TemplateView.as_view(template_name="voting/story.html"), name="story"),',
    1,
)
path.write_text(text, encoding="utf-8")
print("patched urls.py  ->  open http://127.0.0.1:8000/experience/")
