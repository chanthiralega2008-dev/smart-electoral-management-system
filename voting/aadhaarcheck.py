"""Aadhaar check result. The browser reads the Aadhaar card (PIN, address, face) and sends only a few values.
The server cannot see inside the card, so these values are a HELP for the administrator, not a proof."""
import json

FACE_MATCH = 0.6        # distance below this = same person (the same limit the browser uses)
FACE_DOUBT = 0.75


def clean_check(text):
    """Return a safe dict from the hidden field, or {} when it is missing or not valid."""
    if not text:
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    out = {"read": True}
    for key in ("pin_found", "pin_match"):
        v = data.get(key)
        out[key] = v if isinstance(v, bool) else None
    s = data.get("addr_score")
    out["addr_score"] = int(s) if isinstance(s, (int, float)) and not isinstance(s, bool) and 0 <= s <= 100 else None
    d = data.get("face_distance")
    out["face_distance"] = round(float(d), 3) if isinstance(d, (int, float)) and not isinstance(d, bool) and 0 <= d <= 3 else None
    return out


def attach(voter, text):
    check = clean_check(text)
    if check:
        voter.aadhaar_check = check
        voter.save(update_fields=["aadhaar_check"])
    return check


def lines(check):
    """Readable lines for the admin page: list of (text, ok) where ok is True / False / None."""
    if not check:
        return []
    out = []
    pm = check.get("pin_match")
    if pm is True:
        out.append(("PIN code matches the Aadhaar card", True))
    elif pm is False:
        out.append(("PIN code does NOT match the Aadhaar card" if check.get("pin_found") else "PIN code could not be read from the card", False))
    a = check.get("addr_score")
    if a is not None:
        out.append((f"Address words found on the card: {a}%", a >= 50))
    d = check.get("face_distance")
    if d is not None:
        if d < FACE_MATCH:
            out.append((f"Face matches the Aadhaar photo (distance {d})", True))
        elif d < FACE_DOUBT:
            out.append((f"Face is doubtful against the Aadhaar photo (distance {d})", False))
        else:
            out.append((f"Face does NOT match the Aadhaar photo (distance {d})", False))
    return out


def short(check):
    """One word for the list page: ok / check / none."""
    ls = lines(check)
    if not ls:
        return "none"
    return "ok" if all(ok is not False for _, ok in ls) else "check"
