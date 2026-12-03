"""Administrator activity log (audit trail)."""
from .models import AdminActivity


def log_activity(request, action, target="", detail=""):
    """Record who did what. Never raises."""
    try:
        user = getattr(request, "user", None)
        AdminActivity.objects.create(
            user=user if getattr(user, "is_authenticated", False) else None,
            username=getattr(user, "username", "") or "unknown",
            action=action[:60],
            target=str(target)[:200],
            detail=str(detail)[:300],
        )
    except Exception as err:     # pragma: no cover
        print(f"[AUDIT LOG ERROR] {err}")
