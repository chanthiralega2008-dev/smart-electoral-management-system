"""JSON API used by the ESP32 booth machine.

POST /api/scan/  {booth_id, key, uid}                -> eligibility + candidate list
POST /api/vote/  {booth_id, key, uid, candidate_no}  -> stores the vote, returns the staff slip
"""
import hmac
import json

from django.db import IntegrityError
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import alerts, facecheck, services
from .models import Booth


def _body(request):
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
        return data if isinstance(data, dict) else None
    except (ValueError, UnicodeDecodeError):
        return None


def _booth(data):
    try:
        booth = Booth.objects.select_related("district").get(pk=int(data.get("booth_id")))
    except (TypeError, ValueError, Booth.DoesNotExist):
        return None
    if not hmac.compare_digest(str(data.get("key", "")), booth.device_key):
        return None
    return booth


def _denied(exc):
    return JsonResponse(
        {"ok": False, "code": exc.code, "message": exc.message, "lcd1": exc.lcd1, "lcd2": exc.lcd2}
    )


@csrf_exempt
@require_POST
def scan(request):
    data = _body(request)
    if data is None:
        return JsonResponse({"ok": False, "code": "BAD_JSON", "message": "Invalid JSON"}, status=400)
    booth = _booth(data)
    if booth is None:
        return JsonResponse({"ok": False, "code": "BAD_DEVICE", "message": "Unknown booth or key"}, status=403)
    try:
        election, voter = services.check_eligibility(data.get("uid"), booth)
    except services.VoteDenied as exc:
        alerts.record_denial(exc, booth, data.get("uid"))
        return _denied(exc)
    candidates = [
        {"no": c.number, "name": c.name, "party": c.party} for c in services.candidates_for(voter)
    ]
    if not candidates:
        return _denied(services.VoteDenied("NO_CANDIDATES", "No candidates", "No candidates", "for constituency"))
    if facecheck.needs_face(voter):
        facecheck.start(booth, voter)
        return JsonResponse({"ok": True, "face_required": True, "voter_name": voter.name})
    return JsonResponse(
        {
            "ok": True,
            "voter_name": voter.name,
            "constituency": voter.constituency.name,
            "candidates": candidates,
        }
    )


@csrf_exempt
@require_POST
def vote(request):
    data = _body(request)
    if data is None:
        return JsonResponse({"ok": False, "code": "BAD_JSON", "message": "Invalid JSON"}, status=400)
    booth = _booth(data)
    if booth is None:
        return JsonResponse({"ok": False, "code": "BAD_DEVICE", "message": "Unknown booth or key"}, status=403)
    try:
        _election, _voter = services.check_eligibility(data.get("uid"), booth)
        if facecheck.needs_face(_voter) and not facecheck.passed(booth, _voter):
            raise services.VoteDenied("FACE_REQUIRED", "Face check not done", "Face not checked", "Scan card again")
        log, voter = services.cast_vote(data.get("uid"), booth, data.get("candidate_no"))
    except services.VoteDenied as exc:
        alerts.record_denial(exc, booth, data.get("uid"))
        return _denied(exc)
    except IntegrityError:
        exc = services.VoteDenied("ALREADY_VOTED", "Already voted", "Already voted", "Thank you")
        alerts.record_denial(exc, booth, data.get("uid"))
        return _denied(exc)
    return JsonResponse(
        {
            "ok": True,
            "transaction_id": log.transaction_id,
            "slip": services.make_slip_lines(log, voter, booth),
        }
    )


@csrf_exempt
@require_POST
def face_status(request):
    """The ESP32 polls this after a card scan that answered face_required."""
    data = _body(request)
    if data is None:
        return JsonResponse({"ok": False, "code": "BAD_JSON", "message": "Invalid JSON"}, status=400)
    booth = _booth(data)
    if booth is None:
        return JsonResponse({"ok": False, "code": "BAD_DEVICE", "message": "Unknown booth or key"}, status=403)
    try:
        election, voter = services.check_eligibility(data.get("uid"), booth)
    except services.VoteDenied as exc:
        alerts.record_denial(exc, booth, data.get("uid"))
        return JsonResponse(
            {"ok": False, "status": "fail", "code": exc.code, "message": exc.message, "lcd1": exc.lcd1, "lcd2": exc.lcd2}
        )
    state = "match"
    if facecheck.needs_face(voter):
        check = facecheck.current(booth, voter)
        if check is None:
            check = facecheck.start(booth, voter)
        state = {"match": "match", "override": "match", "fail": "fail"}.get(check.status, "pending")
    if state == "match":
        candidates = [
            {"no": c.number, "name": c.name, "party": c.party} for c in services.candidates_for(voter)
        ]
        return JsonResponse({"ok": True, "status": "match", "voter_name": voter.name, "candidates": candidates})
    if state == "fail":
        return JsonResponse({"ok": True, "status": "fail", "lcd1": "Face not matched", "lcd2": "See the officer"})
    return JsonResponse({"ok": True, "status": "pending"})
