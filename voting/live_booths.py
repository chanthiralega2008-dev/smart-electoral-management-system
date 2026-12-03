"""Live booth-wise Male / Female turnout for the administrator.

Uses VoteLog (WHO voted + WHERE) only. It never touches the Vote table,
so the secret ballot (who voted for whom) stays hidden.
"""
from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone

from . import alerts as alert_service
from .models import Booth, VoteLog
from .services import get_active_election


def _data():
    election = get_active_election()
    booths = list(Booth.objects.select_related("district", "constituency").order_by("district__name", "name"))
    rows = {}
    for b in booths:
        rows[b.id] = {
            "id": b.id,
            "name": b.name,
            "place": b.constituency.name if b.constituency_id else b.district.name,
            "registered": b.assigned_voters.count(),
            "male": 0, "female": 0, "other": 0,
        }
    if election:
        logs = VoteLog.objects.filter(election=election).values_list("booth_id", "voter__gender")
        for booth_id, gender in logs:
            r = rows.get(booth_id)
            if r is None:
                continue
            if gender == "M":
                r["male"] += 1
            elif gender == "F":
                r["female"] += 1
            else:
                r["other"] += 1
    out = []
    for r in rows.values():
        r["total"] = r["male"] + r["female"] + r["other"]
        r["percent"] = round(r["total"] * 100 / r["registered"]) if r["registered"] else 0
        out.append(r)
    totals = {k: sum(r[k] for r in out) for k in ("registered", "male", "female", "other", "total")}
    totals["percent"] = round(totals["total"] * 100 / totals["registered"]) if totals["registered"] else 0
    return {
        "election": election.name if election else "",
        "booths": out,
        "totals": totals,
        "alerts": alert_service.summary(),
        "updated": timezone.localtime().strftime("%I:%M:%S %p"),
    }


@staff_member_required(login_url="admin:login")
def booth_turnout_data(request):
    return JsonResponse(_data())


@staff_member_required(login_url="admin:login")
def booth_turnout(request):
    from django.contrib import admin
    ctx = dict(admin.site.each_context(request), title="Live booth turnout", data=_data())
    return render(request, "admin/booth_turnout.html", ctx)
