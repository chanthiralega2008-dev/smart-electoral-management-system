"""Staff page: the browser makes the face patterns for photos that have none yet (imported voters)."""
import json

from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from .facephoto import clean_patterns, find_duplicates
from .models import Voter


@staff_member_required
def face_batch(request):
    items = [
        {"id": v.pk, "voter_id": v.voter_id, "name": v.name, "url": v.photo.url}
        for v in Voter.objects.exclude(photo="").order_by("voter_id")
        if not v.face_patterns
    ]
    return render(request, "voting/face_batch.html", {"items": items})


@staff_member_required
@require_POST
def face_batch_save(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
        voter = Voter.objects.get(pk=int(data["id"]))
    except (ValueError, KeyError, Voter.DoesNotExist):
        return JsonResponse({"ok": False, "error": "bad request"}, status=400)
    patterns = clean_patterns(json.dumps([data.get("pattern")]))
    if not patterns:
        return JsonResponse({"ok": False, "error": "bad pattern"}, status=400)
    dups = find_duplicates(voter, patterns)
    voter.face_patterns = patterns
    if dups:
        voter.photo_note = ("Possible duplicate of: " + ", ".join(dups[:5]))[:200]
    voter.save(update_fields=["face_patterns", "photo_note"])
    return JsonResponse({"ok": True, "duplicates": dups})
