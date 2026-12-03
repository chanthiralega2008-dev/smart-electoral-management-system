from datetime import timedelta

from django import forms
from django.conf import settings
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.utils import timezone

from .models import GENDER_CHOICES, Booth, ChangeRequest, Complaint, Constituency, District, TempVotingRequest, Voter
from .services import get_active_election


class BootstrapMixin:
    """Give every widget a Bootstrap class."""

    def _style(self):
        for field in self.fields.values():
            widget = field.widget
            css = "form-select" if isinstance(widget, forms.Select) else "form-control"
            widget.attrs["class"] = (widget.attrs.get("class", "") + " " + css).strip()


class VoterLoginForm(BootstrapMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Voter ID"
        self._style()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.groups.filter(name="ControlRoomAdmin").exists():
            raise forms.ValidationError("Please use the super admin login page.", code="invalid_login")


class RegisterForm(BootstrapMixin, forms.Form):
    name = forms.CharField(max_length=80, label="Full name")
    date_of_birth = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), label="Date of birth")
    gender = forms.ChoiceField(choices=GENDER_CHOICES, label="Gender")
    aadhaar_card = forms.FileField(label="Aadhaar card")
    tenth_marksheet = forms.FileField(label="10th mark sheet")
    twelfth_marksheet = forms.FileField(label="12th mark sheet")
    phone = forms.RegexField(regex=r"^\d{10}$", label="Mobile number (10 digits)",
                             error_messages={"invalid": "Enter a 10-digit mobile number."})
    email = forms.EmailField(label="Email (notifications are sent here)")
    address = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}))
    declaration = forms.BooleanField(
        label="I declare that I am an Indian citizen, the details are true, and I am not registered as a voter anywhere else."
    )
    password1 = forms.CharField(widget=forms.PasswordInput, label="Password")
    password2 = forms.CharField(widget=forms.PasswordInput, label="Confirm password")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()
        self.fields["declaration"].widget.attrs["class"] = "form-check-input"

    def clean_date_of_birth(self):
        dob = self.cleaned_data["date_of_birth"]
        election = get_active_election()
        day = election.vote_date if election else timezone.localdate()
        if dob > timezone.localdate():
            raise forms.ValidationError("Date of birth cannot be in the future.")
        age = day.year - dob.year - ((day.month, day.day) < (dob.month, dob.day))
        if age < 18:
            raise forms.ValidationError(
                f"You must be 18 or older on the election date ({day:%d-%m-%Y}). You will be {age}."
            )
        return dob

    def clean(self):
        data = super().clean()
        if data.get("password1") and data.get("password1") != data.get("password2"):
            self.add_error("password2", "Passwords do not match.")
        if data.get("password1"):
            try:
                password_validation.validate_password(data["password1"])
            except forms.ValidationError as exc:
                self.add_error("password1", exc)
        return data

    def save(self):
        d = self.cleaned_data
        voter_id = Voter.generate_voter_id()          # issued by the system, not typed by the user
        user = User.objects.create_user(username=voter_id, email=d["email"], password=d["password1"])
        return Voter.objects.create(
            user=user, voter_id=voter_id, name=d["name"], phone=d["phone"], address=d["address"],
            date_of_birth=d["date_of_birth"], gender=d["gender"],
            aadhaar_card=d["aadhaar_card"], tenth_marksheet=d["tenth_marksheet"],
            twelfth_marksheet=d["twelfth_marksheet"],
            registration_status="pending",
        )


class ChangeRequestForm(BootstrapMixin, forms.ModelForm):
    """Name change, address change and booth change (booth change stays inside the voter's constituency)."""

    class Meta:
        model = ChangeRequest
        fields = ["kind", "new_value", "new_booth", "proof"]
        labels = {
            "kind": "What do you want to change?",
            "new_value": "New name / new address / reason for booth change",
            "new_booth": "New booth (for booth change, inside your constituency)",
            "proof": "Proof (required for address change; optional for booth change)",
        }
        widgets = {"new_value": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        self.voter = kwargs.pop("voter")
        # mode "booth" = a page only for booth change; mode "profile" = name / address change only
        self.mode = kwargs.pop("mode", None)
        super().__init__(*args, **kwargs)
        self.fields["new_booth"].queryset = (
            Booth.objects.filter(constituency=self.voter.constituency).exclude(pk=self.voter.booth_id)
        )
        if self.mode == "booth":
            del self.fields["kind"]
            self.fields["new_value"].label = "Reason for the booth change (for example health or distance)"
            self.fields["new_value"].help_text = ""
            self.fields["new_booth"].label = "New booth (only booths of your own constituency)"
            self.fields["new_booth"].required = True
            self.fields["proof"].label = "Proof (optional, for example a medical certificate)"
            self.fields["proof"].help_text = ""
            self.instance.kind = "booth"
        elif self.mode == "profile":
            del self.fields["new_booth"]
            self.fields["kind"].choices = [("", "---------")] + [c for c in ChangeRequest.KIND_CHOICES if c[0] != "booth"]
            self.fields["new_value"].label = "New name / new address"
            self.fields["new_value"].help_text = ""
            # name and address changes: Aadhaar card (PDF) is compulsory, nothing else is accepted
            self.fields["proof"].required = True
            self.fields["proof"].label = "Aadhaar card (PDF only, required)"
            self.fields["proof"].help_text = "Upload your Aadhaar card as a PDF. Needed for both name and address change."
            self.fields["proof"].widget.attrs["accept"] = "application/pdf,.pdf"
        self._style()

    def clean(self):
        data = super().clean()
        if self.mode == "booth":
            data["kind"] = "booth"
        kind = data.get("kind")
        if kind in ("name", "address") and not (data.get("new_value") or "").strip():
            self.add_error("new_value", "Enter the new value.")
        if kind == "booth":
            if not data.get("new_booth"):
                self.add_error("new_booth", "Select the new booth.")
            if not (data.get("new_value") or "").strip():
                self.add_error("new_value", "Enter the reason (for example health or distance).")
        if kind == "address" and not data.get("proof"):
            self.add_error("proof", "Upload an address proof (rent agreement / utility bill / Aadhaar).")
        if self.mode == "profile" and data.get("proof"):
            self._check_pdf(data["proof"])
        if ChangeRequest.objects.filter(voter=self.voter, kind=kind, status="pending").exists():
            raise forms.ValidationError("You already have a pending request of this type.")
        return data

    def _check_pdf(self, upload):
        """Only a real PDF file is accepted as the Aadhaar card."""
        name = (getattr(upload, "name", "") or "").lower()
        head = upload.read(5)
        upload.seek(0)
        if not name.endswith(".pdf") or head != b"%PDF-":
            self.add_error("proof", "Upload your Aadhaar card as a PDF file only.")

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.voter = self.voter
        if obj.kind == "booth":
            obj.old_booth = self.voter.booth      # shown as "Old booth" to the voter and the admin
        if commit:
            obj.save()
        return obj


class ComplaintForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Complaint
        fields = ["subject", "message"]
        widgets = {"message": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()


class TempRequestForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = TempVotingRequest
        fields = ["destination_district", "temp_address", "proof"]
        labels = {"destination_district": "District where you want to vote"}
        widgets = {"temp_address": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        self.voter = kwargs.pop("voter")
        self.election = get_active_election()
        super().__init__(*args, **kwargs)
        self.fields["destination_district"].queryset = District.objects.exclude(pk=self.voter.home_district.pk if self.voter.home_district else None)
        self._style()

    def clean(self):
        data = super().clean()
        if self.election is None:
            raise forms.ValidationError("There is no active election right now.")
        min_days = getattr(settings, "TEMP_REQUEST_MIN_DAYS", 30)
        last_day = self.election.vote_date - timedelta(days=min_days)
        if timezone.localdate() > last_day:
            raise forms.ValidationError(
                f"Outstation requests must be made at least {min_days} days before the election "
                f"({self.election.vote_date:%d-%m-%Y}). The last day to apply was {last_day:%d-%m-%Y}."
            )
        if TempVotingRequest.objects.filter(
            voter=self.voter, election=self.election, status__in=["pending", "approved"]
        ).exists():
            raise forms.ValidationError("You already have a pending or approved outstation request for this election.")
        return data

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.voter = self.voter
        obj.election = self.election
        if commit:
            obj.save()
        return obj
