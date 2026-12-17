"""Booth laptop pages for the face check (staff login needed). Open it as http://localhost:8000/face-verify/
so the browser allows the webcam."""
import json

from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from . import audit, facecheck
from .models import Booth, FaceCheck


def _json(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
        return data if isinstance(data, dict) else None
    except (ValueError, UnicodeDecodeError):
        return None


@staff_member_required
def page(request):
    booths = [{"id": b.pk, "name": str(b)} for b in Booth.objects.select_related("district")]
    return render(request, "voting/face_verify.html", {"booths": booths, "frames": facecheck.FRAMES})


@staff_member_required
def pending(request):
    try:
        booth = Booth.objects.get(pk=int(request.GET.get("booth", "")))
    except (ValueError, Booth.DoesNotExist):
        return JsonResponse({"pending": None})
    check = facecheck.pending_for(booth)
    if check is None:
        return JsonResponse({"pending": None})
    v = check.voter
    return JsonResponse({
        "pending": {
            "id": check.pk, "voter_id": v.voter_id, "name": v.name,
            "photo": v.photo.url if v.photo else "", "attempts": check.attempts,
        }
    })


@staff_member_required
@require_POST
def submit(request):
    data = _json(request)
    if data is None:
        return JsonResponse({"ok": False, "error": "bad request"}, status=400)
    try:
        check = FaceCheck.objects.select_related("voter").get(pk=int(data.get("check_id")))
        check = facecheck.evaluate(check, data.get("frames"))
    except (TypeError, ValueError, FaceCheck.DoesNotExist):
        return JsonResponse({"ok": False, "error": "bad request"}, status=400)
    return JsonResponse({
        "ok": True, "status": check.status, "attempts": check.attempts,
        "matched": check.matched_frames, "frames": facecheck.FRAMES,
        "distance": check.distance, "max_tries": facecheck.MAX_TRIES,
    })


@staff_member_required
@require_POST
def override(request):
    data = _json(request)
    reason = ((data or {}).get("reason") or "").strip()
    if data is None or len(reason) < 5:
        return JsonResponse({"ok": False, "error": "Type a reason (at least 5 letters)."}, status=400)
    try:
        check = FaceCheck.objects.select_related("voter").get(pk=int(data.get("check_id")))
    except (TypeError, ValueError, FaceCheck.DoesNotExist):
        return JsonResponse({"ok": False, "error": "bad request"}, status=400)
    if check.status == "match":
        return JsonResponse({"ok": True, "status": "match"})
    facecheck.override(check, request.user.username, reason)
    audit.log_activity(request, "Face check override", check.voter.voter_id, reason)
    return JsonResponse({"ok": True, "status": "override"})
