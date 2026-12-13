"""Reject with a reason: the administrator must type why, and the voter gets it by notification and email."""
from django import forms
from django.contrib import messages
from django.contrib.admin import helpers
from django.template.response import TemplateResponse


class RejectReasonForm(forms.Form):
    reason = forms.CharField(
        max_length=180,
        widget=forms.Textarea(attrs={"rows": 3, "style": "width:100%;max-width:520px"}),
        label="Reason (the voter receives this by notification and email)",
    )


def reject_with_reason(modeladmin, request, queryset, title, do_reject, log_name):
    """Show a page asking for the reason, then reject every selected item with it.
    do_reject(obj, reason) must return True when it rejected the item."""
    from .audit import log_activity

    if "apply" in request.POST:
        form = RejectReasonForm(request.POST)
        if form.is_valid():
            reason = form.cleaned_data["reason"].strip()
            done = 0
            for obj in queryset:
                if do_reject(obj, reason):
                    log_activity(request, log_name, obj, reason)
                    done += 1
            modeladmin.message_user(
                request, f"{done} rejected. The voter(s) were told the reason by notification and email.",
                level=messages.WARNING,
            )
            return None
    else:
        form = RejectReasonForm()
    context = {
        **modeladmin.admin_site.each_context(request),
        "title": title,
        "form": form,
        "objects": list(queryset),
        "opts": modeladmin.model._meta,
        "action_checkbox_name": helpers.ACTION_CHECKBOX_NAME,
        "action": request.POST.get("action", ""),
    }
    return TemplateResponse(request, "admin/voting/reject_reason.html", context)
