from django import template

from .. import alerts as alert_service

register = template.Library()


@register.simple_tag
def scan_alert_summary():
    try:
        return alert_service.summary()
    except Exception:            # tables missing before migrate: show nothing
        return {"double": 0, "wrong": 0, "unknown": 0, "other": 0, "total": 0}
