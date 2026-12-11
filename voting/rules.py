"""Automatic checks and assignment for voter registration (demo of what the Election Commission does).

* Roll freeze: name / address / booth changes and new registrations close 12 days before the election.
* PIN code -> constituency -> booth. A booth holds at most BOOTH_CAPACITY voters; voters are spread over
  the booths of the constituency and a new booth is opened automatically when all are full.
* RFID: every approved voter gets a unique 8-character code (digits and letters, like a real card UID).
  Replace it with the real card UID later by editing the voter.
* Verification checklist the administrator sees before approving.
"""
import secrets
from datetime import timedelta

from django.conf import settings
from django.db.models import Count
from django.utils import timezone


def freeze_days():
    return getattr(settings, "ROLL_FREEZE_DAYS", 12)


def booth_capacity():
    return getattr(settings, "BOOTH_CAPACITY", 1200)


def roll_status(election=None):
    """Is the electoral roll still open for changes and new registrations?"""
    from .services import get_active_election

    election = election or get_active_election()
    days = freeze_days()
    if election is None:
        return {"open": True, "days": days, "last_day": None, "election": None}
    last_day = election.vote_date - timedelta(days=days)
    return {"open": timezone.localdate() <= last_day, "days": days, "last_day": last_day, "election": election}


def freeze_message(what):
    st = roll_status()
    return (
        f"{what} must be made at least {st['days']} days before the election "
        f"({st['election'].vote_date:%d-%m-%Y}). The last day was {st['last_day']:%d-%m-%Y}."
    )


# ----------------------------------------------------------------- RFID
def new_rfid_code():
    from .models import Voter

    while True:
        code = secrets.token_hex(4).upper()          # 8 characters: 0-9 and A-F
        if not Voter.objects.filter(rfid_uid=code).exists():
            return code


# ----------------------------------------------------------------- PIN code, constituency, booth
def pincode_constituency(code):
    from .models import Pincode

    row = Pincode.objects.select_related("constituency__district").filter(code=(code or "").strip()).first()
    return row.constituency if row else None


def assign_booth(constituency, exclude=None):
    """Least-filled booth of the constituency; open a new booth when every booth is full."""
    from .models import Booth

    cap = booth_capacity()
    booths = list(
        Booth.objects.filter(constituency=constituency)
        .annotate(n=Count("assigned_voters"))
        .order_by("n", "id")
    )
    exclude_booth = exclude.booth_id if exclude is not None else None
    for b in booths:
        load = b.n - (1 if exclude_booth == b.pk else 0)
        if load < cap:
            return b
    return Booth.objects.create(
        name=f"{constituency.name[:60]} Booth {len(booths) + 1}",
        district=constituency.district,
        constituency=constituency,
    )


def apply_pincode(voter, code):
    """Set PIN code, constituency and booth from the PIN code. Raises ValueError for an unknown PIN code."""
    const = pincode_constituency(code)
    if const is None:
        raise ValueError(f"PIN code {code} is not served by any constituency. Add it under Pincodes first.")
    moved = voter.constituency_id != const.pk
    voter.pincode = code.strip()
    voter.constituency = const
    if moved or voter.booth_id is None:
        voter.booth = None
        voter.booth = assign_booth(const, exclude=voter)
    return const


def auto_assign(voter):
    """At application time: choose constituency and booth from the voter's PIN code."""
    if voter.pincode and pincode_constituency(voter.pincode):
        apply_pincode(voter, voter.pincode)
        voter.save()
        return True
    return False


def rebalance(capacity=None):
    """Spread the voters of every constituency evenly over its booths (opening booths when needed)."""
    from math import ceil

    from .models import Booth, Constituency, Voter

    cap = capacity or booth_capacity()
    summary = []
    for const in Constituency.objects.select_related("district"):
        voters = list(Voter.objects.filter(constituency=const).exclude(registration_status="rejected").order_by("id"))
        if not voters:
            continue
        booths = list(Booth.objects.filter(constituency=const).order_by("id"))
        need = max(ceil(len(voters) / cap), 1)
        while len(booths) < need:
            booths.append(Booth.objects.create(
                name=f"{const.name[:60]} Booth {len(booths) + 1}", district=const.district, constituency=const))
        use = booths[:max(need, 1)]
        for i, v in enumerate(voters):
            target = use[i % len(use)]
            if v.booth_id != target.pk:
                Voter.objects.filter(pk=v.pk).update(booth=target)
        summary.append((const.name, len(voters), len(use)))
    return summary


# ----------------------------------------------------------------- verification checklist
def checks(voter):
    """Checklist like the one an Electoral Registration Officer follows.
    Returns a list of (key, label, ok, detail)."""
    from .models import Voter
    from .services import get_active_election

    out = []
    existing = getattr(voter, "registration_type", "new") == "existing"
    election = get_active_election()
    day = election.vote_date if election else timezone.localdate()

    if not existing:
        age = voter.age_on(day)
        out.append(("age", "Age 18+ on election day", age is not None and age >= 18,
                    "Date of birth missing" if age is None else f"Age on {day:%d-%m-%Y}: {age}"))
    out.append(("identity", "Identity proof (Aadhaar) uploaded", bool(voter.aadhaar_card), ""))
    if not existing:
        out.append(("ageproof", "Age proof (10th mark sheet) uploaded", bool(voter.tenth_marksheet), ""))
        out.append(("phone", "Mobile number is 10 digits", bool(voter.phone) and voter.phone.isdigit() and len(voter.phone) == 10, ""))
        const = pincode_constituency(voter.pincode) if voter.pincode else None
        out.append(("pincode", "PIN code belongs to a constituency", const is not None,
                    f"{voter.pincode} -> {const.name}" if const else "PIN code missing or not mapped"))
        dup = Voter.objects.filter(name__iexact=voter.name, date_of_birth=voter.date_of_birth, phone=voter.phone) \
            .exclude(pk=voter.pk).exclude(registration_status="rejected").exists()
        out.append(("duplicate", "Not already registered (name, date of birth, mobile)", not dup,
                    "Another voter has the same name, date of birth and mobile" if dup else ""))
    return out


def verification_failures(voter):
    """Failures that block approval. The strict list applies to applications made through the portal form
    (they carry a PIN code); the age rule is enforced separately by Voter.approve_registration."""
    if not voter.pincode:
        return []
    return [f"{label}" + (f" ({detail})" if detail else "")
            for key, label, ok, detail in checks(voter) if not ok and key != "age"]


def roll_notice():
    """One line for the pages: the 12-day rule, the last day and the days left."""
    st = roll_status()
    if st["election"] is None:
        return ""
    last = st["last_day"]
    if st["open"]:
        left = (last - timezone.localdate()).days
        return (f"Name, address and booth changes and new applications must be made at least {st['days']} days "
                f"before the election. Last day: {last:%d-%m-%Y} ({left} day(s) left).")
    return (f"Applications and changes are closed. They had to be made at least {st['days']} days before the election "
            f"({st['election'].vote_date:%d-%m-%Y}). The last day was {last:%d-%m-%Y}.")


def outstation_status(election=None):
    """Outstation (temporary address) requests must be made at least TEMP_REQUEST_MIN_DAYS before the election."""
    from .services import get_active_election

    election = election or get_active_election()
    days = getattr(settings, "TEMP_REQUEST_MIN_DAYS", 30)
    if election is None:
        return {"open": True, "days": days, "last_day": None, "election": None}
    last_day = election.vote_date - timedelta(days=days)
    return {"open": timezone.localdate() <= last_day, "days": days, "last_day": last_day, "election": election}


def outstation_notice():
    st = outstation_status()
    if st["election"] is None:
        return ""
    last = st["last_day"]
    if st["open"]:
        left = (last - timezone.localdate()).days
        return (f"Outstation voting requests must be made at least {st['days']} days before the election. "
                f"Last day: {last:%d-%m-%Y} ({left} day(s) left).")
    return (f"Outstation voting requests are closed. They had to be made at least {st['days']} days before the election "
            f"({st['election'].vote_date:%d-%m-%Y}). The last day was {last:%d-%m-%Y}.")



# ----------------------------------------------------------------- voter photo
def photo_state(voter, election=None):
    """needed / update / pending / approved / rejected for the active election. 'open' follows the same freeze as the roll."""
    from .services import get_active_election

    election = election or get_active_election()
    st = roll_status(election)
    if election is None:
        return {"state": "none", "open": st["open"], "election": None, "last_day": None}
    if voter.photo_election_id == election.pk and voter.photo_status in ("pending", "approved", "rejected"):
        state = voter.photo_status
    else:
        state = "update" if voter.photo else "needed"
    return {"state": state, "open": st["open"], "election": election, "last_day": st["last_day"]}
