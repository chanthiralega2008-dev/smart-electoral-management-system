"""Voter photo + face pattern: validation, saving, duplicate check.
The face pattern (128 numbers) is made in the browser by face-api. The server only stores and compares it."""
import base64
import json
import math
import re

from django.core.files.base import ContentFile
from django.utils import timezone

MAX_BYTES = 2 * 1024 * 1024
DUPLICATE_DISTANCE = 0.45          # smaller than this = very likely the same face


def _decode_data_url(data_url):
    if not data_url or "," not in data_url:
        return None
    head, body = data_url.split(",", 1)
    if not head.startswith("data:image/"):
        return None
    try:
        return base64.b64decode(body)
    except Exception:
        return None


def image_ext(raw):
    if raw[:3] == b"\xff\xd8\xff":
        return "jpg"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    return None


def clean_patterns(text):
    """Return a list of 1-5 face patterns (each 128 numbers), or [] when missing or wrong."""
    if not text:
        return []
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if not isinstance(data, list) or not (1 <= len(data) <= 5):
        return []
    out = []
    for item in data:
        if not isinstance(item, list) or len(item) != 128:
            return []
        try:
            vals = [round(float(x), 5) for x in item]
        except (TypeError, ValueError):
            return []
        if any(math.isnan(v) or math.isinf(v) for v in vals):
            return []
        out.append(vals)
    return out


def distance(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def best_distance(patterns_a, patterns_b):
    best = None
    for a in patterns_a:
        for b in patterns_b:
            d = distance(a, b)
            if best is None or d < best:
                best = d
    return best


def find_duplicates(voter, patterns):
    """Voter IDs of OTHER voters whose face pattern is almost the same. Only a flag for the admin."""
    from .models import Voter

    found = []
    for other in Voter.objects.exclude(pk=voter.pk).exclude(photo_status="rejected"):
        if not other.face_patterns:
            continue
        d = best_distance(patterns, other.face_patterns or [])
        if d is not None and d < DUPLICATE_DISTANCE:
            found.append(other.voter_id)
    return found


def save_photo(voter, election, data_url="", upload=None, patterns_text=""):
    """Save the photo for this election. Returns (True, "") or (False, "reason")."""
    raw = None
    if data_url:
        raw = _decode_data_url(data_url)
    elif upload is not None:
        if upload.size > MAX_BYTES:
            return False, "The photo is too large. Please use a photo under 2 MB."
        raw = upload.read()
    if not raw:
        return False, "Please take or choose a photo."
    if len(raw) > MAX_BYTES:
        return False, "The photo is too large. Please use a photo under 2 MB."
    ext = image_ext(raw)
    if ext is None:
        return False, "Please use a JPG or PNG photo."

    patterns = clean_patterns(patterns_text)
    note = ""
    if patterns:
        dups = find_duplicates(voter, patterns)
        if dups:
            note = "Possible duplicate of: " + ", ".join(dups[:5])
    else:
        note = "No face pattern (file upload). Check the photo by eye."

    safe = re.sub(r"[^A-Za-z0-9_-]", "_", voter.voter_id)
    voter.photo.save(f"{safe}.{ext}", ContentFile(raw), save=False)
    voter.face_patterns = patterns
    voter.photo_status = "pending"
    voter.photo_election = election
    voter.photo_uploaded_at = timezone.now()
    voter.photo_note = note[:200]
    voter.save()
    return True, ""
