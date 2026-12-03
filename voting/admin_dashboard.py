"""Numbers for the themed admin home page (shown only on /admin/)."""
from django.urls import reverse
from django.utils import timezone

from .models import ChangeRequest, Complaint, TempVotingRequest, VoteLog, Voter
from .services import get_active_election


GROUPS = [
    ("People and requests", "bi-people", ["Voter", "ChangeRequest", "TempVotingRequest", "Complaint", "Notification"]),
    ("Election setup", "bi-calendar-check", ["Election", "District", "Constituency", "Candidate", "Booth"]),
    ("Security and audit", "bi-shield-check", ["VoteLog", "ScanAlert", "AdminActivity"]),
    ("Accounts", "bi-person-gear", ["User", "Group"]),
]
ICONS = {
    "Voter": "bi-people", "ChangeRequest": "bi-pencil-square", "TempVotingRequest": "bi-signpost-split",
    "Complaint": "bi-chat-left-text", "Notification": "bi-bell", "Election": "bi-calendar-check",
    "District": "bi-pin-map", "Constituency": "bi-map", "Candidate": "bi-person-badge", "Booth": "bi-geo-alt",
    "VoteLog": "bi-check2-square", "ScanAlert": "bi-shield-exclamation", "AdminActivity": "bi-clipboard-data",
    "User": "bi-person-gear", "Group": "bi-diagram-3",
}


def tile_sections(request):
    """The admin model list as grouped, clickable tiles (every model the user may open or add)."""
    from django.contrib import admin

    models = {}
    for app in admin.site.get_app_list(request):
        for m in app["models"]:
            if m.get("admin_url") or m.get("add_url"):
                models[m["object_name"]] = m
    used, sections = set(), []
    for title, icon, names in GROUPS:
        items = [{**models[n], "icon": ICONS.get(n, "bi-folder2-open")} for n in names if n in models]
        used.update(n for n in names if n in models)
        if items:
            sections.append({"title": title, "icon": icon, "items": items})
    rest = [{**m, "icon": "bi-folder2-open"} for n, m in models.items() if n not in used]
    if rest:
        sections.append({"title": "Other", "icon": "bi-grid", "items": rest})
    return sections


def _when(election):
    days = (election.vote_date - timezone.localdate()).days
    if days > 1:
        return f"{days} days to go"
    if days == 1:
        return "tomorrow"
    if days == 0:
        return "election day"
    return "completed" if days == -1 else f"completed {-days} days ago"


def dashboard_context(request=None):
    election = get_active_election()
    voter_list = reverse("admin:voting_voter_changelist")
    links = {
        "voters_pending": voter_list + "?registration_status__exact=pending",
        "elections": reverse("admin:voting_election_changelist"),
    }
    voted = VoteLog.objects.filter(election=election).count() if election else 0
    stats = [
        {"label": "Registered voters", "value": Voter.objects.count(), "icon": "bi-people", "url": voter_list},
        {"label": "Pending registrations", "value": Voter.objects.filter(registration_status="pending").count(),
         "icon": "bi-person-check", "url": links["voters_pending"], "warn": True},
        {"label": "Pending outstation requests", "value": TempVotingRequest.objects.filter(status="pending").count(),
         "icon": "bi-signpost-split", "url": reverse("admin:voting_tempvotingrequest_changelist") + "?status__exact=pending", "warn": True},
        {"label": "Pending change requests", "value": ChangeRequest.objects.filter(status="pending").count(),
         "icon": "bi-pencil-square", "url": reverse("admin:voting_changerequest_changelist") + "?status__exact=pending", "warn": True},
        {"label": "Open complaints", "value": Complaint.objects.filter(status="open").count(),
         "icon": "bi-chat-left-text", "url": reverse("admin:voting_complaint_changelist") + "?status__exact=open", "warn": True},
        {"label": "RFID cards not mapped", "value": Voter.objects.filter(rfid_uid__isnull=True).count(),
         "icon": "bi-credit-card-2-front", "url": voter_list, "warn": True},
        {"label": "Voted so far", "value": voted, "icon": "bi-check2-square",
         "url": reverse("admin:voting_votelog_changelist")},
    ]
    info = None
    if election:
        info = {"name": election.name, "vote_date": election.vote_date, "when": _when(election)}
    data = {"dash_stats": stats, "dash_election": info, "dash_links": links}
    if request is not None:
        data["dash_sections"] = tile_sections(request)
    return data
