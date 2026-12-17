from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import redirect, render

from .forms import ChangeRequestForm, ComplaintForm, ExistingVoterRegisterForm, RegisterForm, TempRequestForm
from .guide import GUIDE_STEPS
from .models import (
    Candidate,
    ChangeRequest,
    Complaint,
    Constituency,
    TempVotingRequest,
    Vote,
    VoteLog,
    Voter,
)
from .services import get_active_election, voting_district_for
from .superadmin import is_superadmin, superadmin_required


def voter_required(view):
    """Login required AND the account must be linked to a voter record."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        voter = getattr(request.user, "voter", None)
        if voter is None:
            if request.user.is_staff:
                return redirect("admin:index")
            if is_superadmin(request.user):
                return redirect("control_room")
            messages.info(request, "This account is not linked to a voter record.")
            return redirect("home")
        request.voter = voter
        return view(request, *args, **kwargs)

    return login_required(wrapper)


def _require_approved(request):
    """Requests are allowed only after the administrator has verified the voter (age 18+)."""
    if request.voter.registration_status != "approved":
        messages.warning(
            request,
            "Your registration is not approved yet. You can use this after the administrator verifies your age proof.",
        )
        return redirect("dashboard")
    return None


def home(request):
    return render(request, "voting/home.html", {"election": get_active_election()})


def how_to_vote(request):
    return render(request, "voting/how_to_vote.html", {"steps": GUIDE_STEPS})


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = RegisterForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        voter = form.save()
        from .aadhaarcheck import attach

        attach(voter, request.POST.get("aadhaar_check", ""))
        from .services import notify

        notify(voter, f"Registration received. Your Voter ID is {voter.voter_id}. Use it with your password to log in.")
        request.session["applied_voter_id"] = voter.voter_id
        return redirect("apply_done")
    return render(
        request,
        "voting/form_page.html",
        {"form": form, "title": "Voter application", "button": "Apply", "multipart": True,
         "help": "You must be 18 or older on the election date. Upload your Aadhaar card, 10th mark sheet and 12th mark sheet. The administrator will set your constituency from your Aadhaar address."},
    )


def register_existing(request):
    """People who already have a voter ID register with it. The administrator approves before login."""
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = ExistingVoterRegisterForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        voter = form.save()
        from .aadhaarcheck import attach

        attach(voter, request.POST.get("aadhaar_check", ""))
        from .services import notify

        notify(voter, f"Registration received. Your Voter ID is {voter.voter_id}. Use it with your password to log in.")
        request.session["applied_voter_id"] = voter.voter_id
        return redirect("apply_done")
    booth_map = {str(b.pk): (b.constituency_id or "") for b in form.fields["booth"].queryset}
    district_booths = {str(b.pk): b.district_id for b in form.fields["booth"].queryset if b.constituency_id is None}
    const_district = {str(c.pk): c.district_id for c in form.fields["constituency"].queryset}
    return render(request, "voting/register_existing.html", {
        "form": form, "booth_map": booth_map, "district_booths": district_booths, "const_district": const_district,
    })


def apply_done(request):
    """Shown right after applying: only the Voter ID and the wait-for-approval note."""
    voter_id = request.session.get("applied_voter_id")
    if not voter_id:
        return redirect("home")
    return render(request, "voting/apply_done.html", {"voter_id": voter_id})


@voter_required
def dashboard(request):
    voter = request.voter
    election = get_active_election()
    voting_place = voting_district_for(voter, election) if election else voter.home_district
    voted = bool(election and VoteLog.objects.filter(voter=voter, election=election).exists())
    context = {
        "voter": voter,
        "election": election,
        "voting_place": voting_place,
        "voted": voted,
        "change_requests": voter.change_requests.exclude(kind="booth").select_related("new_booth")[:10],
        "booth_requests": voter.change_requests.filter(kind="booth").select_related("old_booth", "new_booth")[:10],
        "complaints": voter.complaints.all()[:10],
        "temp_requests": voter.temp_requests.select_related("destination_district", "booth")[:10],
        "notifications": voter.notifications.all()[:10],
        "roll_open": __import__("voting.rules", fromlist=["roll_status"]).roll_status()["open"],
        "outstation_open": __import__("voting.rules", fromlist=["outstation_status"]).outstation_status()["open"],
        "photo": __import__("voting.rules", fromlist=["photo_state"]).photo_state(voter, election),
    }
    return render(request, "voting/dashboard.html", context)


@voter_required
def photo_upload(request):
    """Voter uploads (or refreshes) the face photo for the active election."""
    from .facephoto import save_photo
    from .rules import photo_state
    from .services import notify

    voter = request.voter
    election = get_active_election()
    ps = photo_state(voter, election)
    if election is None:
        messages.info(request, "No active election.")
        return redirect("dashboard")
    if ps["state"] == "approved":
        messages.info(request, "Your photo is already verified for this election.")
        return redirect("dashboard")
    if not ps["open"]:
        messages.warning(request, "Photo upload is closed for this election.")
        return redirect("dashboard")
    if request.method == "POST":
        ok, err = save_photo(
            voter, election,
            data_url=request.POST.get("photo_data", ""),
            upload=request.FILES.get("photo_file"),
            patterns_text=request.POST.get("face_patterns", ""),
        )
        if ok:
            notify(voter, "Photo received. The administrator will verify it.")
            messages.success(request, "Photo received. The administrator will verify it.")
            return redirect("dashboard")
        messages.error(request, err)
    return render(request, "voting/photo_upload.html", {"voter": voter, "election": election, "ps": ps})


@voter_required
def change_request_new(request):
    blocked = _require_approved(request)
    if blocked:
        return blocked
    from .rules import roll_notice, roll_status

    if not roll_status()["open"]:
        return render(request, "voting/locked.html", {"notice": roll_notice()})
    mode = "booth" if request.GET.get("kind") == "booth" else "profile"
    form = ChangeRequestForm(request.POST or None, request.FILES or None, voter=request.voter, mode=mode)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Request sent to the administrator.")
        return redirect("dashboard")
    title = "Booth change request" if mode == "booth" else "Name / address change"
    help_text = (
        f"Your current booth: {request.voter.booth.name if request.voter.booth else 'not assigned'}. "
        "You can choose another booth only inside your own constituency. The administrator will approve it."
    ) if mode == "booth" else ""
    return render(request, "voting/form_page.html", {"form": form, "title": title, "button": "Send request", "multipart": True, "help": help_text})


@voter_required
def complaint_new(request):
    form = ComplaintForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.voter = request.voter
        obj.save()
        messages.success(request, "Complaint registered.")
        return redirect("dashboard")
    return render(request, "voting/form_page.html", {"form": form, "title": "Register a complaint", "button": "Submit complaint"})


@voter_required
def temp_request_new(request):
    blocked = _require_approved(request)
    if blocked:
        return blocked
    from .rules import outstation_notice, outstation_status

    if not outstation_status()["open"]:
        return render(request, "voting/locked.html", {
            "notice": outstation_notice(),
            "lock_title": "Outstation request is locked",
            "lock_text": "Outstation voting requests are closed for this election.",
        })
    form = TempRequestForm(request.POST or None, request.FILES or None, voter=request.voter)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Outstation voting request sent. You will be notified after review.")
        return redirect("dashboard")
    return render(
        request,
        "voting/form_page.html",
        {
            "form": form,
            "title": "Outstation (temporary) voting request",
            "button": "Apply",
            "multipart": True,
            "help": f"Apply at least {settings.TEMP_REQUEST_MIN_DAYS} days before the election. "
                    f"Maximum {settings.TEMP_ROUTE_QUOTA} voters from one district can be approved for each destination district.",
        },
    )


@superadmin_required
def control_room(request):
    """Admin dashboard: candidate-wise, constituency-wise and local / other-place counts."""
    election = get_active_election()
    rows = []
    totals = {"votes": 0, "local": 0, "outstation": 0}
    for const in Constituency.objects.select_related("district"):
        candidates = list(
            const.candidates.annotate(
                votes=Count("vote", filter=Q(vote__election=election)) if election else Count("vote", filter=Q(pk__isnull=True))
            ).order_by("number")
        )
        votes_qs = Vote.objects.filter(election=election, constituency=const) if election else Vote.objects.none()
        total = votes_qs.count()
        outstation = votes_qs.filter(outstation=True).count()
        for c in candidates:
            c.pct = round(c.votes * 100 / total) if total else 0
        ranked = sorted(candidates, key=lambda c: -c.votes)
        winner, margin, tie = None, 0, False
        if total and ranked:
            margin = ranked[0].votes - (ranked[1].votes if len(ranked) > 1 else 0)
            tie = margin == 0 and len(ranked) > 1
            winner = None if tie else ranked[0]
        registered = const.voters.count()
        rows.append(
            {
                "const": const,
                "candidates": candidates,
                "total": total,
                "local": total - outstation,
                "outstation": outstation,
                "registered": registered,
                "winner": winner,
                "margin": margin,
                "tie": tie,
                "turnout": round(total * 100 / registered) if registered else 0,
            }
        )
        totals["votes"] += total
        totals["outstation"] += outstation
    totals["local"] = totals["votes"] - totals["outstation"]

    context = {
        "election": election,
        "rows": rows,
        "totals": totals,
        "pending_changes": ChangeRequest.objects.filter(status="pending").select_related("voter"),
        "pending_temp": TempVotingRequest.objects.filter(status="pending").select_related("voter", "destination_district"),
        "approved_slots": TempVotingRequest.objects.filter(status="approved").select_related("voter", "booth", "destination_district").order_by("booth", "slot_time"),
        "open_complaints": Complaint.objects.filter(status="open").select_related("voter"),
        "unmapped_voters": Voter.objects.filter(rfid_uid__isnull=True).count(),
        "pending_registrations": Voter.objects.filter(registration_status="pending").select_related("constituency"),
    }
    return render(request, "voting/control_room.html", context)
