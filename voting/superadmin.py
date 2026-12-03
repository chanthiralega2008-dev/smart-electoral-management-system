"""Super admin: a separate login that opens ONLY the control room,
and only on the day after an election's vote date."""
from datetime import timedelta
from functools import wraps

from django import forms
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.shortcuts import redirect, render
from django.utils import timezone

from .models import Election
from .services import get_active_election

GROUP = "ControlRoomAdmin"


def is_superadmin(user):
    return bool(user and user.is_authenticated and user.groups.filter(name=GROUP).exists())


def login_open():
    """True only today == (some election's vote_date + 1 day)."""
    yesterday = timezone.localdate() - timedelta(days=1)
    return Election.objects.filter(vote_date=yesterday).exists()


def context(request):
    """Template context processor: gives templates `is_superadmin` (and the admin home dashboard numbers)."""
    data = {"is_superadmin": is_superadmin(getattr(request, "user", None))}
    match = getattr(request, "resolver_match", None)
    if match is not None and match.view_name == "admin:index":
        try:
            from .admin_dashboard import dashboard_context

            data.update(dashboard_context(request))
        except Exception:  # the dashboard numbers must never break the admin page
            pass
    return data


def superadmin_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not is_superadmin(request.user):
            messages.info(request, "Control room is only for the super admin. Please log in here.")
            return redirect("superadmin_login")
        if not login_open():
            logout(request)
            messages.error(request, "Control room is available only on the day after the election.")
            return redirect("superadmin_login")
        return view(request, *args, **kwargs)

    return wrapper


class SuperAdminLoginForm(forms.Form):
    username = forms.CharField(widget=forms.TextInput(attrs={"class": "form-control", "autofocus": True}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={"class": "form-control"}))


def superadmin_login(request):
    if is_superadmin(request.user) and login_open():
        return redirect("control_room")
    form = SuperAdminLoginForm(request.POST or None)
    open_now = login_open()
    election = get_active_election()
    opens_on = election.vote_date + timedelta(days=1) if election else None
    if request.method == "POST" and form.is_valid():
        if not open_now:
            messages.error(request, "Super admin login is allowed only on the day after the election.")
        else:
            user = authenticate(
                request, username=form.cleaned_data["username"], password=form.cleaned_data["password"]
            )
            if user is not None and is_superadmin(user):
                login(request, user)
                return redirect("control_room")
            messages.error(request, "Invalid super admin username or password.")
    return render(request, "voting/superadmin_login.html",
                  {"form": form, "open_now": open_now, "opens_on": opens_on})


def superadmin_logout(request):
    logout(request)
    return redirect("superadmin_login")
