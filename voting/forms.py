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

    account_notice = None

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        voter = getattr(user, "voter", None)
        if voter is not None and voter.registration_status == "pending":
            self.account_notice = {
                "kind": "pending",
                "title": "Application under review",
                "text": "Your application is waiting for approval. You can log in after the administrator verifies your documents.",
            }
            raise forms.ValidationError(self.account_notice["text"], code="not_approved")
        if voter is not None and voter.registration_status == "rejected":
            note = (voter.registration_note or "").strip()
            self.account_notice = {
                "kind": "rejected",
                "title": "Application not approved",
                "text": "Your application was not approved. " + (note + " " if note else "") + "Please contact the administrator.",
            }
            raise forms.ValidationError(self.account_notice["text"], code="rejected")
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
    pincode = forms.RegexField(regex=r"^\d{6}$", label="PIN code",
                               error_messages={"invalid": "Enter the 6-digit PIN code of your address."})
    photo_data = forms.CharField(required=False, widget=forms.HiddenInput)
    face_patterns = forms.CharField(required=False, widget=forms.HiddenInput)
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

    def clean_pincode(self):
        from .rules import pincode_constituency

        code = self.cleaned_data["pincode"]
        if pincode_constituency(code) is None:
            raise forms.ValidationError("This PIN code is not served by any constituency in this system.")
        return code

    def clean(self):
        data = super().clean()
        from .rules import freeze_message, roll_status

        if not roll_status()["open"]:
            raise forms.ValidationError(freeze_message("New voter applications"))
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
        voter = Voter.objects.create(
            user=user, voter_id=voter_id, name=d["name"], phone=d["phone"], address=d["address"],
            date_of_birth=d["date_of_birth"], gender=d["gender"],
            aadhaar_card=d["aadhaar_card"], tenth_marksheet=d["tenth_marksheet"],
            twelfth_marksheet=d["twelfth_marksheet"], pincode=d["pincode"],
            registration_status="pending",
        )
        from .rules import auto_assign

        auto_assign(voter)            # constituency and booth come from the PIN code
        _attach_photo(voter, d)
        return voter


class ExistingVoterRegisterForm(BootstrapMixin, forms.Form):
    """For people who already hold a voter ID: they register with it, choose constituency and booth,
    and the administrator approves before they can log in."""

    voter_id = forms.RegexField(regex=r"^[A-Za-z0-9/-]{6,20}$", label="Your existing Voter ID",
                                error_messages={"invalid": "Enter your Voter ID (6 to 20 letters or digits)."})
    name = forms.CharField(max_length=80, label="Full name")
    date_of_birth = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), label="Date of birth")
    aadhaar_card = forms.FileField(label="Aadhaar card")
    tenth_marksheet = forms.FileField(label="10th mark sheet")
    twelfth_marksheet = forms.FileField(label="12th mark sheet")
    phone = forms.RegexField(regex=r"^\d{10}$", label="Mobile number (10 digits)",
                             error_messages={"invalid": "Enter a 10-digit mobile number."})
    email = forms.EmailField(label="Email (notifications are sent here)")
    address = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}))
    pincode = forms.RegexField(regex=r"^\d{6}$", label="PIN code",
                               error_messages={"invalid": "Enter the 6-digit PIN code of your address."})
    constituency = forms.ModelChoiceField(queryset=Constituency.objects.select_related("district"), label="Constituency")
    booth = forms.ModelChoiceField(queryset=Booth.objects.select_related("district", "constituency"), label="Booth")
    photo_data = forms.CharField(required=False, widget=forms.HiddenInput)
    face_patterns = forms.CharField(required=False, widget=forms.HiddenInput)
    password1 = forms.CharField(widget=forms.PasswordInput, label="Password")
    password2 = forms.CharField(widget=forms.PasswordInput, label="Confirm password")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["booth"].label_from_instance = lambda b: f"{b.name} - {b.constituency or b.district.name}"
        self._style()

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

    def clean_voter_id(self):
        vid = self.cleaned_data["voter_id"].strip().upper()
        if Voter.objects.filter(voter_id__iexact=vid).exists() or User.objects.filter(username__iexact=vid).exists():
            raise forms.ValidationError("This Voter ID is already registered. Please log in.")
        return vid

    def clean(self):
        data = super().clean()
        c, b = data.get("constituency"), data.get("booth")
        if c and b and not (b.constituency_id == c.pk or (b.constituency_id is None and b.district_id == c.district_id)):
            self.add_error("booth", "This booth does not belong to the selected constituency.")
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
        user = User.objects.create_user(username=d["voter_id"], email=d["email"], password=d["password1"])
        voter = Voter.objects.create(
            user=user, voter_id=d["voter_id"], name=d["name"], phone=d["phone"], address=d["address"],
            date_of_birth=d["date_of_birth"], pincode=d["pincode"],
            constituency=d["constituency"], booth=d["booth"], aadhaar_card=d["aadhaar_card"],
            tenth_marksheet=d["tenth_marksheet"], twelfth_marksheet=d["twelfth_marksheet"],
            registration_status="pending", registration_type="existing",
        )
        _attach_photo(voter, d)
        return voter


class ChangeRequestForm(BootstrapMixin, forms.ModelForm):
    """Name change, address change and booth change (booth change stays inside the voter's constituency)."""

    class Meta:
        model = ChangeRequest
        fields = ["kind", "new_value", "new_pincode", "new_booth", "proof"]
        labels = {
            "kind": "What do you want to change?",
            "new_value": "New name / new address / reason for booth change",
            "new_booth": "New booth (for booth change, inside your constituency)",
            "new_pincode": "PIN code of the new address (address change)",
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
            del self.fields["new_pincode"]
        elif self.mode == "profile":
            del self.fields["new_booth"]
            self.fields["kind"].choices = [("", "---------")] + [c for c in ChangeRequest.KIND_CHOICES if c[0] != "booth"]
            self.fields["new_value"].label = "New name / new address"
            self.fields["new_value"].help_text = ""
        self._style()

    def clean(self):
        data = super().clean()
        if self.mode == "booth":
            data["kind"] = "booth"
        kind = data.get("kind")
        if kind in ("name", "address", "booth"):
            from .rules import freeze_message, roll_status

            if not roll_status()["open"]:
                raise forms.ValidationError(freeze_message("Name, address and booth changes"))
        if kind == "address":
            from .rules import pincode_constituency

            pin = (data.get("new_pincode") or "").strip()
            if not pin:
                self.add_error("new_pincode", "Enter the PIN code of the new address.")
            elif not (pin.isdigit() and len(pin) == 6) or pincode_constituency(pin) is None:
                self.add_error("new_pincode", "This PIN code is not served by any constituency in this system.")
        if kind in ("name", "address") and not (data.get("new_value") or "").strip():
            self.add_error("new_value", "Enter the new value.")
        if kind == "booth":
            if not data.get("new_booth"):
                self.add_error("new_booth", "Select the new booth.")
            if not (data.get("new_value") or "").strip():
                self.add_error("new_value", "Enter the reason (for example health or distance).")
        if kind == "address" and not data.get("proof"):
            self.add_error("proof", "Upload an address proof (rent agreement / utility bill / Aadhaar).")
        if ChangeRequest.objects.filter(voter=self.voter, kind=kind, status="pending").exists():
            raise forms.ValidationError("You already have a pending request of this type.")
        return data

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



def _attach_photo(voter, data):
    """Optional face photo given while registering. It never stops the registration."""
    if not data.get("photo_data"):
        return
    try:
        from .facephoto import save_photo

        save_photo(voter, get_active_election(), data_url=data["photo_data"], patterns_text=data.get("face_patterns", ""))
    except Exception as exc:
        print(f"[PHOTO ERROR] {exc}")
