"""Run once from the project root:  python apply_admin_theme.py
Tells Django to also look in voting/admin_templates (so the admin pages use the new theme).
Only settings.py is touched; a .bak copy is saved."""
import re
import shutil
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
settings = next(iter(root.glob("*/settings.py")), None)
if settings is None:
    print("FAILED: settings.py not found")
    sys.exit(1)
text = settings.read_text(encoding="utf-8")
if "admin_templates" in text:
    print("skip   settings.py (already patched)")
    sys.exit(0)
if "BASE_DIR" not in text:
    print("FAILED: BASE_DIR not found in settings.py - send this message to Claude")
    sys.exit(1)
m = re.search(r"([\"']DIRS[\"']\s*:\s*\[)", text)
if not m:
    print("FAILED: TEMPLATES -> DIRS not found in settings.py - send this message to Claude")
    sys.exit(1)
shutil.copy(settings, str(settings) + ".bak")
text = text[:m.end()] + 'BASE_DIR / "voting" / "admin_templates", ' + text[m.end():]
settings.write_text(text, encoding="utf-8")
print("patched settings.py (admin theme templates)")
