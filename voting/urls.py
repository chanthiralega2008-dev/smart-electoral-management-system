from django.views.generic import TemplateView
from django.contrib.auth import views as auth_views
from django.urls import path

from . import api, face_batch, face_verify, superadmin, translate, views
from .forms import VoterLoginForm

urlpatterns = [
    path("experience/", TemplateView.as_view(template_name="voting/story.html"), name="story"),
    path("", views.home, name="home"),
    path("how-to-vote/", views.how_to_vote, name="how_to_vote"),
    path("register/", views.register, name="register"),
    path("register/existing/", views.register_existing, name="register_existing"),
    path("apply/done/", views.apply_done, name="apply_done"),
    path("login/", auth_views.LoginView.as_view(template_name="voting/login.html", authentication_form=VoterLoginForm), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("photo/", views.photo_upload, name="photo_upload"),
    path("face-batch/", face_batch.face_batch, name="face_batch"),
    path("face-batch/save/", face_batch.face_batch_save, name="face_batch_save"),
    path("request/change/", views.change_request_new, name="change_request_new"),
    path("request/complaint/", views.complaint_new, name="complaint_new"),
    path("request/outstation/", views.temp_request_new, name="temp_request_new"),
    path("control-room/", views.control_room, name="control_room"),
    path("superadmin/login/", superadmin.superadmin_login, name="superadmin_login"),
    path("superadmin/logout/", superadmin.superadmin_logout, name="superadmin_logout"),
    path("lang/<str:code>/", translate.set_language, name="set_language"),
    path("api/scan/", api.scan, name="api_scan"),
    path("api/vote/", api.vote, name="api_vote"),
    path("api/face_status/", api.face_status, name="api_face_status"),
    path("face-verify/", face_verify.page, name="face_verify"),
    path("face-verify/pending/", face_verify.pending, name="face_verify_pending"),
    path("face-verify/submit/", face_verify.submit, name="face_verify_submit"),
    path("face-verify/override/", face_verify.override, name="face_verify_override"),
]
