"""Record refused booth scans (wrong booth, double vote, unknown card ...) for the administrator."""
from datetime import timedelta

from django.utils import timezone

from .models import ScanAlert, Voter

KIND_BY_CODE = {
    "ALREADY_VOTED": "DOUBLE_VOTE",
    "WRONG_BOOTH": "WRONG_BOOTH",
    "UNKNOWN_CARD": "UNKNOWN_CARD",
    "NOT_APPROVED": "OTHER",
    "UNDER_AGE": "OTHER",
    "WRONG_DATE": "OTHER",
}


def record_denial(exc, booth, uid):
    """Never raises: a logging problem must not stop the booth machine."""
    try:
        kind = KIND_BY_CODE.get(exc.code)
        if kind is None:
            return None
        uid = (uid or "").replace(" ", "").upper()[:20]
        recent = timezone.now() - timedelta(seconds=10)
        if ScanAlert.objects.filter(uid=uid, code=exc.code, booth=booth, created_at__gte=recent).exists():
            return None          # the machine retried the same scan
        voter = Voter.objects.filter(rfid_uid=uid).first() if uid else None
        return ScanAlert.objects.create(
            kind=kind, code=exc.code, booth=booth, voter=voter, uid=uid, message=exc.message[:200]
        )
    except Exception as err:     # pragma: no cover
        print(f"[ALERT LOG ERROR] {err}")
        return None


def summary():
    """Counts of unresolved alerts for the admin dashboard."""
    open_alerts = ScanAlert.objects.filter(resolved=False)
    return {
        "double": open_alerts.filter(kind="DOUBLE_VOTE").count(),
        "wrong": open_alerts.filter(kind="WRONG_BOOTH").count(),
        "unknown": open_alerts.filter(kind="UNKNOWN_CARD").count(),
        "other": open_alerts.filter(kind="OTHER").count(),
        "total": open_alerts.count(),
    }
