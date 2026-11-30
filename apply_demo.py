"""Run once from the project root:  python apply_demo.py
Adds the winner + margin calculation to the control room view (views.py). A .bak copy is saved."""
import shutil
import sys
from pathlib import Path

path = Path(__file__).resolve().parent / "voting" / "views.py"
text = path.read_text(encoding="utf-8")
if "winner = None" in text:
    print("skip   views.py (already patched)")
    sys.exit(0)

edits = [
    ("        for c in candidates:\n            c.pct = round(c.votes * 100 / total) if total else 0\n",
     "        for c in candidates:\n            c.pct = round(c.votes * 100 / total) if total else 0\n"
     "        ranked = sorted(candidates, key=lambda c: -c.votes)\n"
     "        winner, margin, tie = None, 0, False\n"
     "        if total and ranked:\n"
     "            margin = ranked[0].votes - (ranked[1].votes if len(ranked) > 1 else 0)\n"
     "            tie = margin == 0 and len(ranked) > 1\n"
     "            winner = None if tie else ranked[0]\n"),
    ('                "registered": registered,\n',
     '                "registered": registered,\n'
     '                "winner": winner,\n'
     '                "margin": margin,\n'
     '                "tie": tie,\n'),
]
for old, new in edits:
    if old not in text:
        print("FAILED: could not find this in views.py:\n   ", old.strip().splitlines()[0])
        sys.exit(1)
    text = text.replace(old, new, 1)
shutil.copy(path, str(path) + ".bak")
path.write_text(text, encoding="utf-8")
print("patched views.py (winner + margin)")
