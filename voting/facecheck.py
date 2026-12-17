"""Face check at the booth.

Card scan -> the server opens a "pending" FaceCheck for that booth and voter.
The booth laptop (webcam page /face-verify/) sends 4 live face patterns; the server compares them
with the voter's stored patterns. 3 of the 4 frames must match. The ESP32 polls /api/face_status/.
"""
import json
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .facephoto import best_distance, clean_patterns
from .models import FaceCheck, ScanAlert

FRAMES = 4                 # live frames the laptop sends
NEED = 3                   # frames that must match
MAX_TRIES = 3              # attempts before the check is marked failed
PENDING_MINUTES = 2        # a waiting check older than this is ignored
VALID_MINUTES = 10         # a matched check can be used to vote for this long


def distance_limit():
    """Smaller = stricter. Add FACE_MATCH_DISTANCE = 0.5 in settings.py to tune it."""
    return float(getattr(settings, "FACE_MATCH_DISTANCE", 0.55))


def enabled():
    """Add FACE_CHECK = False in settings.py to switch the face check off."""
    return bool(getattr(settings, "FACE_CHECK", True))


def needs_face(voter):
    """Only voters who have a stored face pattern are checked."""
    return enabled() and bool(voter.face_patterns)


def start(booth, voter):
    FaceCheck.objects.filter(booth=booth, status="pending").delete()
    return FaceCheck.objects.create(booth=booth, voter=voter)


def current(booth, voter):
    check = FaceCheck.objects.filter(booth=booth, voter=voter).order_by("-id").first()
    if check is None:
        return None
    age = timezone.now() - check.created_at
    if check.status == "pending" and age > timedelta(minutes=PENDING_MINUTES):
        return None
    if age > timedelta(minutes=VALID_MINUTES):
        return None
    return check


def passed(booth, voter):
    check = current(booth, voter)
    return check is not None and check.status in ("match", "override")


def pending_for(booth):
    since = timezone.now() - timedelta(minutes=PENDING_MINUTES)
    return (
        FaceCheck.objects.filter(booth=booth, status="pending", created_at__gte=since)
        .select_related("voter")
        .order_by("-id")
        .first()
    )


def evaluate(check, raw_frames):
    """Compare the live frames with the stored patterns. Returns the updated FaceCheck.
    Raises ValueError when the frames are not 4 valid face patterns."""
    if check.status != "pending":
        return check
    frames = clean_patterns(json.dumps(raw_frames))
    if len(frames) != FRAMES:
        raise ValueError("need %d face frames" % FRAMES)
    stored = check.voter.face_patterns or []
    limit = distance_limit()
    dists = [best_distance([f], stored) for f in frames]
    dists = [d for d in dists if d is not None]
    matched = sum(1 for d in dists if d < limit)
    check.attempts += 1
    check.matched_frames = matched
    check.distance = round(min(dists), 4) if dists else None
    if matched >= NEED:
        check.status = "match"
        check.decided_at = timezone.now()
        check.note = "Face matched (%d of %d frames)" % (matched, FRAMES)
    elif check.attempts >= MAX_TRIES:
        check.status = "fail"
        check.decided_at = timezone.now()
        check.note = "Face did not match (%d of %d frames)" % (matched, FRAMES)
        _alert(check)
    check.save()
    return check


def override(check, username, reason):
    check.status = "override"
    check.decided_by = (username or "")[:150]
    check.note = ("Staff override: " + reason)[:200]
    check.decided_at = timezone.now()
    check.save()
    return check


def _alert(check):
    try:
        ScanAlert.objects.create(
            kind="OTHER", code="FACE_FAIL", booth=check.booth, voter=check.voter,
            uid=(check.voter.rfid_uid or "")[:20], message=check.note[:200],
        )
    except Exception as err:     # pragma: no cover - logging must never stop the booth
        print(f"[FACE ALERT ERROR] {err}")
