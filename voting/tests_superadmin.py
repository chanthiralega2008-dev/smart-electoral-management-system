from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.urls import reverse
from django.utils import timezone

from .superadmin import GROUP
from .tests import BaseCase


class SuperAdminTests(BaseCase):
    def setUp(self):
        super().setUp()
        self.sa = User.objects.create_user("sa", password="pw12345")
        self.sa.groups.add(Group.objects.get_or_create(name=GROUP)[0])
        self.boss = User.objects.create_user("boss", password="pw12345", is_staff=True, is_superuser=True)

    def set_day(self, delta):
        self.election.vote_date = timezone.localdate() + timedelta(days=delta)
        self.election.save()

    def test_login_blocked_before_and_on_election_day(self):
        for delta in (45, 0):
            self.set_day(delta)
            r = self.client.post(reverse("superadmin_login"), {"username": "sa", "password": "pw12345"})
            self.assertEqual(r.status_code, 200)
            self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_works_day_after_election(self):
        self.set_day(-1)
        r = self.client.post(reverse("superadmin_login"), {"username": "sa", "password": "pw12345"})
        self.assertRedirects(r, reverse("control_room"))
        self.assertContains(self.client.get(reverse("control_room")), "Other-place")

    def test_session_is_cut_when_date_no_longer_matches(self):
        self.set_day(-1)
        self.client.login(username="sa", password="pw12345")
        self.set_day(-5)
        r = self.client.get(reverse("control_room"))
        self.assertRedirects(r, reverse("superadmin_login"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_normal_admin_and_voter_cannot_open_control_room(self):
        self.set_day(-1)
        self.client.force_login(self.boss)
        self.assertEqual(self.client.get(reverse("control_room")).status_code, 302)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)
        self.client.force_login(User.objects.get(username="V1"))
        self.assertEqual(self.client.get(reverse("control_room")).status_code, 302)

    def test_super_admin_cannot_use_admin_panel_or_voter_login(self):
        self.set_day(-1)
        self.client.force_login(self.sa)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)
        self.client.logout()
        r = self.client.post(reverse("login"), {"username": "sa", "password": "pw12345"})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_wrong_password(self):
        self.set_day(-1)
        self.client.post(reverse("superadmin_login"), {"username": "sa", "password": "bad"})
        self.assertNotIn("_auth_user_id", self.client.session)
