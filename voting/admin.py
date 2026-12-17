from django import forms
from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html

from .models import (
    AdminActivity,
    Booth,
    Candidate,
    ChangeRequest,
    Complaint,
    Constituency,
    District,
    Election,
    Notification,
    ScanAlert,
    TempVotingRequest,
    Vote,
    VoteLog,
    Voter,
)
from .models import Pincode
from .rules import checks
from .audit import log_activity
from .services import get_active_election, notify

admin.site.site_header = "Smart Electoral Management - Administrator"
admin.site.site_title = "Smart Electoral"
admin.site.index_title = "Review requests, map RFID cards, manage booths"


@admin.register(District)
class DistrictAdmin(admin.ModelAdmin):
    search_fields = ["name"]


@admin.register(Constituency)
class ConstituencyAdmin(admin.ModelAdmin):
    list_display = ["name", "district"]
    list_filter = ["district"]
    search_fields = ["name"]


@admin.register(Candidate)
class CandidateAdmin(admin.ModelAdmin):
    list_display = ["number", "name", "party", "constituency"]
    list_filter = ["constituency"]


@admin.register(Election)
class ElectionAdmin(admin.ModelAdmin):
    list_display = ["name", "vote_date", "is_active"]


@admin.register(Booth)
class BoothAdmin(admin.ModelAdmin):
    list_display = ["id", "name", "district", "constituency", "device_key", "start_time", "slot_minutes"]
    list_filter = ["district", "constituency"]
    readonly_fields = []


class VoterAdminForm(forms.ModelForm):
    class Meta:
        model = Voter
        fields = "__all__"

    def clean(self):
        data = super().clean()
        if self.instance.pk and "registration_status" in self.changed_data and data.get("registration_status") == "rejected" \
                and not (data.get("registration_note") or "").strip():
            self.add_error("registration_note", "Write the reason. The voter is told by notification and email.")
        return data


@admin.register(Voter)
class VoterAdmin(admin.ModelAdmin):
    form = VoterAdminForm
    list_display = [
        "voter_id", "name", "phone", "constituency", "booth", "date_of_birth", "age_on_election",
        "aadhaar_link", "tenth_link", "twelfth_link", "registration_type", "registration_status", "photo_badge", "aadhaar_badge", "system_check", "rfid_uid",
    ]
    list_filter = ["registration_status", "photo_status", "constituency__district", "constituency"]
    search_fields = ["voter_id", "name", "phone", "rfid_uid"]
    actions = ["approve_registrations", "reject_registrations", "approve_photos", "reject_photos"]
    exclude = ["face_patterns", "aadhaar_check"]
    readonly_fields = ["photo_preview", "aadhaar_report"]

    def save_model(self, request, obj, form, change):
        was = Voter.objects.filter(pk=obj.pk).values_list("registration_status", flat=True).first() if change else None
        super().save_model(request, obj, form, change)
        if change and was != "rejected" and obj.registration_status == "rejected":
            note = (obj.registration_note or "").strip()
            notify(obj, f"Your registration was rejected. Reason: {note}" if note else "Your registration was rejected.")
        if change:
            tracked = [f for f in ("rfid_uid", "constituency", "booth", "registration_status") if f in form.changed_data]
            if tracked:
                log_activity(request, "Updated voter", obj, "Changed: " + ", ".join(tracked))

    @admin.display(description="Age on election day")
    def age_on_election(self, obj):
        election = get_active_election()
        day = election.vote_date if election else timezone.localdate()
        age = obj.age_on(day)
        return "-" if age is None else age

    @admin.display(description="System check")
    def system_check(self, obj):
        rows = checks(obj)
        bad = [label for _, label, ok, _d in rows if not ok]
        if not bad:
            return format_html('<span style="color:#1f7a3d;font-weight:600">{}/{} passed</span>', len(rows), len(rows))
        return format_html('<span style="color:#b03a2e;font-weight:600" title="{}">{}/{} passed</span>',
                           "; ".join(bad), len(rows) - len(bad), len(rows))

    def _link(self, f, text):
        return format_html('<a href="{}" target="_blank">{}</a>', f.url, text) if f else "-"

    @admin.display(description="Aadhaar")
    def aadhaar_link(self, obj):
        return self._link(obj.aadhaar_card, "View")

    @admin.display(description="10th")
    def tenth_link(self, obj):
        return self._link(obj.tenth_marksheet, "View")

    @admin.display(description="12th")
    def twelfth_link(self, obj):
        return self._link(obj.twelfth_marksheet, "View")

    @admin.display(description="Aadhaar check")
    def aadhaar_badge(self, obj):
        from .aadhaarcheck import short

        word = short(obj.aadhaar_check)
        if word == "none":
            return "-"
        color, text = ("#1f7a3d", "Matches") if word == "ok" else ("#b03a2e", "Check")
        return format_html('<span style="color:{};font-weight:600">{}</span>', color, text)

    @admin.display(description="Aadhaar check (read by the voter's browser)")
    def aadhaar_report(self, obj):
        from django.utils.html import format_html_join

        from .aadhaarcheck import lines

        ls = lines(obj.aadhaar_check)
        if not ls:
            return "Not available (the voter's browser could not read the card). Check the Aadhaar by eye."
        return format_html_join("", '<div style="color:{}">{} {}</div>',
                                (("#1f7a3d" if ok else "#b03a2e", "\u2713" if ok else "\u26A0", t) for t, ok in ls))

    @admin.display(description="Photo")
    def photo_badge(self, obj):
        colors = {"approved": "#1f7a3d", "pending": "#a0592b", "rejected": "#b03a2e"}
        text = obj.get_photo_status_display()
        if obj.photo_note and "duplicate" in obj.photo_note.lower():
            text += " (duplicate?)"
        return format_html('<span style="color:{};font-weight:600" title="{}">{}</span>',
                           colors.get(obj.photo_status, "#7a6a5c"), obj.photo_note, text)

    @admin.display(description="Photo preview")
    def photo_preview(self, obj):
        if not obj.photo:
            return "-"
        return format_html('<a href="{0}" target="_blank"><img src="{0}" style="height:150px;border-radius:10px"></a><div>{1}</div>',
                           obj.photo.url, obj.photo_note)

    @admin.action(description="Approve photo (face is clear)")
    def approve_photos(self, request, queryset):
        done = 0
        for voter in queryset.filter(photo_status="pending"):
            voter.photo_status = "approved"
            voter.save(update_fields=["photo_status"])
            notify(voter, "Your photo is verified.")
            log_activity(request, "Approved voter photo", voter, voter.photo_note)
            done += 1
        self.message_user(request, f"{done} photo(s) approved.", level=messages.SUCCESS)

    @admin.action(description="Reject photo (not clear / wrong person)")
    def reject_photos(self, request, queryset):
        done = 0
        for voter in queryset.filter(photo_status="pending"):
            voter.photo_status = "rejected"
            voter.photo_note = "Photo not clear."
            voter.save(update_fields=["photo_status", "photo_note"])
            notify(voter, "Your photo was not accepted. Please upload it again.")
            log_activity(request, "Rejected voter photo", voter, "Photo not clear.")
            done += 1
        self.message_user(request, f"{done} photo(s) rejected.", level=messages.WARNING)

    @admin.action(description="Approve registration (documents checked, 18+, constituency set)")
    def approve_registrations(self, request, queryset):
        done = 0
        for voter in queryset.exclude(registration_status="approved"):
            try:
                voter.approve_registration()
                log_activity(request, "Approved voter registration", voter, f"Constituency: {voter.constituency}, booth: {voter.booth}")
                done += 1
            except ValueError as exc:
                self.message_user(request, str(exc), level=messages.ERROR)
        if done:
            self.message_user(request, f"{done} registration(s) approved.", level=messages.SUCCESS)

    @admin.action(description="Reject registration (write the reason)")
    def reject_registrations(self, request, queryset):
        from .admin_reject import reject_with_reason

        def do(voter, reason):
            if voter.registration_status != "pending":
                return False
            voter.reject_registration(reason)
            return True

        return reject_with_reason(self, request, queryset, "Reject registration", do, "Rejected voter registration")


class _DecisionAdmin(admin.ModelAdmin):
    """Shared approve / reject actions."""

    actions = ["approve_selected", "reject_selected"]

    @admin.action(description="Approve selected pending requests")
    def approve_selected(self, request, queryset):
        done = 0
        for obj in queryset.filter(status="pending"):
            try:
                obj.approve()
                log_activity(request, f"Approved {obj._meta.verbose_name}", obj)
                done += 1
            except ValueError as exc:
                self.message_user(request, f"{obj}: {exc}", level=messages.ERROR)
        if done:
            self.message_user(request, f"{done} request(s) approved.", level=messages.SUCCESS)

    @admin.action(description="Reject selected pending requests (write the reason)")
    def reject_selected(self, request, queryset):
        from .admin_reject import reject_with_reason

        def do(obj, reason):
            if obj.status != "pending":
                return False
            obj.reject(reason)
            return True

        return reject_with_reason(self, request, queryset, "Reject requests", do, f"Rejected {queryset.model._meta.verbose_name}")


class ChangeRequestAdminForm(forms.ModelForm):
    """For an ADDRESS change the administrator picks the voter's constituency and booth, then approves."""

    assign_constituency = forms.ModelChoiceField(
        queryset=Constituency.objects.select_related("district"), required=False,
        label="Constituency (for address change)",
        help_text="Check the new address and proof, then select the voter's constituency.",
    )
    assign_booth = forms.ModelChoiceField(
        queryset=Booth.objects.select_related("district", "constituency"), required=False,
        label="Booth (for address change)",
        help_text="Select a booth of that constituency (or a district-level booth of the same district).",
    )

    class Meta:
        model = ChangeRequest
        fields = ["status", "admin_note"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assign_booth"].label_from_instance = lambda b: f"{b.name} - {b.constituency or b.district.name + ' (district booth)'}"
        voter = getattr(self.instance, "voter", None) if self.instance.pk else None
        if voter is not None:
            self.fields["assign_constituency"].initial = voter.constituency_id
            self.fields["assign_booth"].initial = voter.booth_id

    def clean(self):
        data = super().clean()
        inst = self.instance
        if inst.pk and inst.status == "pending" and data.get("status") == "rejected" and not (data.get("admin_note") or "").strip():
            self.add_error("admin_note", "Write the reason. The voter is told by notification and email.")
        if inst.pk and inst.kind == "address" and inst.status == "pending" and data.get("status") == "approved":
            c, b = data.get("assign_constituency"), data.get("assign_booth")
            if not c:
                self.add_error("assign_constituency", "Select the constituency before approving an address change.")
            if not b:
                self.add_error("assign_booth", "Select the booth before approving an address change.")
            if c and b:
                inside = b.constituency_id == c.pk or (b.constituency_id is None and b.district_id == c.district_id)
                if not inside:
                    self.add_error("assign_booth", "This booth does not belong to the selected constituency.")
        return data


@admin.register(ChangeRequest)
class ChangeRequestAdmin(_DecisionAdmin):
    form = ChangeRequestAdminForm
    list_display = ["voter", "kind", "old_booth", "new_booth", "new_value", "proof_link", "status", "created_at"]
    list_filter = ["status", "kind"]
    search_fields = ["voter__voter_id", "voter__name"]
    readonly_fields = ["voter", "kind", "new_value", "old_booth", "new_booth", "proof", "created_at", "decided_at"]
    fields = ["voter", "kind", "new_value", "old_booth", "new_booth", "proof", "status", "admin_note",
              "assign_constituency", "assign_booth", "created_at", "decided_at"]

    def get_queryset(self, request):
        """The list shows only PENDING requests. Decided ones move to history:
        open ?status__exact=approved or ?status__exact=rejected, or use the search box to see them."""
        qs = super().get_queryset(request)
        if request.resolver_match and request.resolver_match.url_name.endswith("_changelist"):
            if "status__exact" not in request.GET and not request.GET.get("q"):
                qs = qs.filter(status="pending")
        return qs

    def save_model(self, request, obj, form, change):
        before = ChangeRequest.objects.filter(pk=obj.pk).values_list("status", flat=True).first() if change else None
        if before == "pending" and obj.status in ("approved", "rejected"):
            decision, note = obj.status, obj.admin_note
            obj.status = "pending"
            try:
                if decision == "rejected":
                    obj.reject(note)
                    log_activity(request, "Rejected change request", obj, note)
                    return
                if obj.kind == "address":
                    voter = obj.voter
                    voter.constituency = form.cleaned_data["assign_constituency"]
                    voter.booth = form.cleaned_data["assign_booth"]
                obj.approve(note)
                detail = "Constituency: %s, booth: %s" % (obj.voter.constituency, obj.voter.booth) if obj.kind == "address" else note
                log_activity(request, "Approved change request", obj, detail)
            except ValueError as exc:
                self.message_user(request, f"{obj}: {exc}", level=messages.ERROR)
            return
        super().save_model(request, obj, form, change)

    @admin.display(description="Proof")
    def proof_link(self, obj):
        if obj.proof:
            return format_html('<a href="{}" target="_blank">View proof</a>', obj.proof.url)
        return "-"


class TempRequestAdminForm(forms.ModelForm):
    class Meta:
        model = TempVotingRequest
        fields = ["status", "admin_note"]

    def clean(self):
        data = super().clean()
        if self.instance.pk and self.instance.status == "pending" and data.get("status") == "rejected" \
                and not (data.get("admin_note") or "").strip():
            self.add_error("admin_note", "Write the reason. The voter is told by notification and email.")
        return data


@admin.register(TempVotingRequest)
class TempVotingRequestAdmin(_DecisionAdmin):
    form = TempRequestAdminForm

    list_display = ["voter", "home", "destination_district", "quota", "proof_link", "status", "booth", "slot_time"]
    list_filter = ["status", "destination_district", "election"]
    search_fields = ["voter__voter_id", "voter__name"]
    readonly_fields = ["voter", "election", "destination_district", "temp_address", "proof", "booth", "slot_time", "created_at", "decided_at"]

    def save_model(self, request, obj, form, change):
        before = TempVotingRequest.objects.filter(pk=obj.pk).values_list("status", flat=True).first() if change else None
        if before == "pending" and obj.status in ("approved", "rejected"):
            decision, note = obj.status, obj.admin_note
            obj.status = "pending"
            try:
                if decision == "rejected":
                    obj.reject(note)
                    log_activity(request, "Rejected outstation request", obj, note)
                else:
                    obj.approve(note)
                    log_activity(request, "Approved outstation request", obj, note)
            except ValueError as exc:
                self.message_user(request, f"{obj}: {exc}", level=messages.ERROR)
            return
        super().save_model(request, obj, form, change)

    @admin.display(description="Home district")
    def home(self, obj):
        return obj.voter.home_district

    @admin.display(description="Route quota")
    def quota(self, obj):
        from django.conf import settings

        used = TempVotingRequest.route_count(obj.election, obj.voter.home_district, obj.destination_district)
        return f"{used}/{settings.TEMP_ROUTE_QUOTA} approved"

    @admin.display(description="Proof")
    def proof_link(self, obj):
        if obj.proof:
            return format_html('<a href="{}" target="_blank">View proof</a>', obj.proof.url)
        return "-"


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ["voter", "subject", "status", "created_at"]
    list_filter = ["status"]
    readonly_fields = ["voter", "subject", "message", "created_at"]

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change and "reply" in form.changed_data and obj.reply:
            notify(obj.voter, f"Reply to your complaint '{obj.subject}': {obj.reply}")
            log_activity(request, "Replied to complaint", obj)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["voter", "message", "sms_sent", "created_at"]
    list_filter = ["sms_sent"]


@admin.register(VoteLog)
class VoteLogAdmin(admin.ModelAdmin):
    """Who voted (not for whom)."""

    list_display = ["transaction_id", "voter", "election", "booth", "cast_at"]
    list_filter = ["election", "booth"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False



@admin.register(ScanAlert)
class ScanAlertAdmin(admin.ModelAdmin):
    """Refused booth scans: wrong booth, double-vote attempts, unknown cards."""

    list_display = ["created_at", "alert", "booth", "voter", "uid", "message", "resolved"]
    list_filter = ["resolved", "kind", "booth"]
    search_fields = ["uid", "voter__voter_id", "voter__name"]
    actions = ["mark_resolved"]

    @admin.display(description="Alert", ordering="kind")
    def alert(self, obj):
        colour = {"DOUBLE_VOTE": "#b3261e", "WRONG_BOOTH": "#c77700"}.get(obj.kind, "#6f6256")
        return format_html('<b style="color:{}">{}</b>', colour, obj.get_kind_display())

    @admin.action(description="Mark selected alerts as resolved")
    def mark_resolved(self, request, queryset):
        count = queryset.filter(resolved=False).update(resolved=True)
        if count:
            log_activity(request, "Resolved scan alerts", f"{count} alert(s)")
        self.message_user(request, f"{count} alert(s) marked as resolved.", level=messages.SUCCESS)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(AdminActivity)
class AdminActivityAdmin(admin.ModelAdmin):
    """Audit trail. Read-only so nobody can edit the history."""

    list_display = ["created_at", "username", "action", "target", "detail"]
    list_filter = ["action", "username"]
    search_fields = ["username", "target", "detail"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Pincode)
class PincodeAdmin(admin.ModelAdmin):
    list_display = ["code", "area", "constituency"]
    list_filter = ["constituency__district", "constituency"]
    search_fields = ["code", "area", "constituency__name"]
