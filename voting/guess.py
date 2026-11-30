"""Guess a new voter's constituency from the address text.

The guess is only a SUGGESTION: the voter stays Pending, and the administrator
still checks the Aadhaar address and can change the constituency before approving.
"""
import re

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Constituency, District, Voter


def _norm(text):
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def guess_constituency(address):
    """Return (constituency, reason) or (None, "")."""
    text = " " + _norm(address) + " "
    if not text.strip():
        return None, ""
    # 1) a constituency name written in the address (longest name first: "Madurai East" before "Madurai")
    consts = sorted(Constituency.objects.select_related("district"), key=lambda c: -len(c.name))
    for c in consts:
        if " " + _norm(c.name) + " " in text:
            return c, f"constituency name '{c.name}' found in address"
    # 2) a district name in the address, only if that district has exactly one constituency
    for d in District.objects.all():
        if " " + _norm(d.name) + " " in text:
            cs = list(d.constituencies.all())
            if len(cs) == 1:
                return cs[0], f"district '{d.name}' found in address"
    return None, ""


@receiver(post_save, sender=Voter)
def auto_guess_constituency(sender, instance, created, **kwargs):
    if not created or instance.constituency_id or instance.registration_status != "pending":
        return
    const, reason = guess_constituency(instance.address)
    if const is None:
        return
    note = f"Auto-guessed constituency: {const.name} ({reason}). Administrator: please verify with Aadhaar."
    # update() so that no second save / signal run happens
    Voter.objects.filter(pk=instance.pk).update(constituency=const, registration_note=note)
