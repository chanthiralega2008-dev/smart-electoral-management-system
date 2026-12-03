from django.contrib.auth.models import User
from django.urls import reverse

from .tests import BaseCase


class AdminThemeTests(BaseCase):
    def test_admin_home_shows_dashboard_and_theme(self):
        boss = User.objects.create_user("boss2", password="pw12345", is_staff=True, is_superuser=True)
        self.client.force_login(boss)
        resp = self.client.get(reverse("admin:index"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "voting/admin.css")
        self.assertContains(resp, "Pending registrations")
        self.assertContains(resp, "Registered voters")
        self.assertContains(resp, "voting-btn")
        self.assertContains(resp, reverse("admin:app_list", kwargs={"app_label": "voting"}))

    def test_admin_login_page_uses_theme(self):
        resp = self.client.get(reverse("admin:login"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "voting/admin.css")

    def test_admin_list_page_still_works(self):
        boss = User.objects.create_user("boss3", password="pw12345", is_staff=True, is_superuser=True)
        self.client.force_login(boss)
        self.assertEqual(self.client.get(reverse("admin:voting_voter_changelist")).status_code, 200)
