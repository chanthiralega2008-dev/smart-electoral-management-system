"""Run once from the project root:  python apply_superadmin.py
Patches views.py, urls.py, forms.py, tests.py and settings.py. A .bak copy of each file is saved."""
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
V = ROOT / "voting"
problems = []


def patch(path, edits, marker):
    if not path.exists():
        problems.append(f"{path} not found")
        return
    text = path.read_text(encoding="utf-8")
    if marker in text:
        print(f"skip   {path.name} (already patched)")
        return
    new = text
    for old, rep in edits:
        if old not in new:
            problems.append(f"{path.name}: could not find:\n    {old.strip().splitlines()[0]}")
            return
        new = new.replace(old, rep, 1)
    shutil.copy(path, str(path) + ".bak")
    path.write_text(new, encoding="utf-8")
    print(f"patched {path.name}")


patch(V / "views.py", [
    ("from .services import get_active_election, voting_district_for\n",
     "from .services import get_active_election, voting_district_for\n"
     "from .superadmin import is_superadmin, superadmin_required\n"),
    ('            if request.user.is_staff:\n                return redirect("control_room")\n',
     '            if request.user.is_staff:\n                return redirect("admin:index")\n'
     '            if is_superadmin(request.user):\n                return redirect("control_room")\n'),
    ("@staff_member_required\ndef control_room", "@superadmin_required\ndef control_room"),
], "superadmin_required")

patch(V / "urls.py", [
    ("from . import api, views\n", "from . import api, superadmin, views\n"),
    ('    path("control-room/", views.control_room, name="control_room"),\n',
     '    path("control-room/", views.control_room, name="control_room"),\n'
     '    path("superadmin/login/", superadmin.superadmin_login, name="superadmin_login"),\n'
     '    path("superadmin/logout/", superadmin.superadmin_logout, name="superadmin_logout"),\n'),
], "superadmin_login")

patch(V / "forms.py", [
    ('        self.fields["username"].label = "Voter ID"\n        self._style()\n',
     '        self.fields["username"].label = "Voter ID"\n        self._style()\n\n'
     '    def confirm_login_allowed(self, user):\n'
     '        super().confirm_login_allowed(user)\n'
     '        if user.groups.filter(name="ControlRoomAdmin").exists():\n'
     '            raise forms.ValidationError("Please use the super admin login page.", code="invalid_login")\n'),
], "ControlRoomAdmin")

patch(V / "tests.py", [
    ('        staff = User.objects.create_user("boss", password="pw", is_staff=True)\n'
     '        self.client.force_login(staff)\n',
     '        from django.contrib.auth.models import Group\n'
     '        staff = User.objects.create_user("boss", password="pw")\n'
     '        staff.groups.add(Group.objects.get_or_create(name="ControlRoomAdmin")[0])\n'
     '        self.election.vote_date = timezone.localdate() - timedelta(days=1)\n'
     '        self.election.save()\n'
     '        self.client.force_login(staff)\n'),
], "ControlRoomAdmin")

# settings.py: register the context processor
settings = next(iter(ROOT.glob("*/settings.py")), None)
if settings is None:
    problems.append("settings.py not found")
else:
    text = settings.read_text(encoding="utf-8")
    if "voting.superadmin.context" in text:
        print("skip   settings.py (already patched)")
    else:
        pat = re.compile(r"(?P<ind>[ \t]*)(?P<q>['\"])django\.contrib\.messages\.context_processors\.messages(?P=q),")
        m = pat.search(text)
        if not m:
            problems.append("settings.py: add  'voting.superadmin.context'  to TEMPLATES -> context_processors by hand")
        else:
            shutil.copy(settings, str(settings) + ".bak")
            q, ind = m.group("q"), m.group("ind")
            text = text[:m.end()] + f"\n{ind}{q}voting.superadmin.context{q}," + text[m.end():]
            settings.write_text(text, encoding="utf-8")
            print("patched settings.py")

# admin.py: normal admin must not see the ballots (results are for the super admin only)
adm = V / "admin.py"
if adm.exists():
    text = adm.read_text(encoding="utf-8")
    m = re.search(r"\n\n@admin\.register\(Vote\)\nclass VoteAdmin.*\Z", text, re.S)
    if m:
        shutil.copy(adm, str(adm) + ".bak")
        adm.write_text(text[:m.start()] + "\n", encoding="utf-8")
        print("patched admin.py (VoteAdmin removed)")
    else:
        print("skip   admin.py (VoteAdmin not found)")
else:
    problems.append("admin.py not found")

if problems:
    print("\nSOME STEPS FAILED - send this output to Claude:")
    for p in problems:
        print(" -", p)
    sys.exit(1)
print("\nAll done. Next: python manage.py create_superadmin <username>")
