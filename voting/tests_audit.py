from datetime import date

from django.contrib.auth.models import User
from django.urls import reverse

from .models import AdminActivity, ScanAlert, Voter
from .tests import BaseCase


class ScanAlertTests(BaseCase):
    def test_unknown_card_is_logged(self):
        self.post("api_scan", self.mad_booth, uid="DEADBEEF")
        a = ScanAlert.objects.get()
        self.assertEqual(a.kind, "UNKNOWN_CARD")
        self.assertEqual(a.booth, self.mad_booth)
        self.assertIsNone(a.voter)

    def test_wrong_booth_is_logged_with_voter(self):
        self.post("api_scan", self.mad_booth, uid="AA01")          # Chennai voter at a Madurai booth
        a = ScanAlert.objects.get()
        self.assertEqual(a.kind, "WRONG_BOOTH")
        self.assertEqual(a.voter, self.priya)
        self.assertEqual(a.booth, self.mad_booth)

    def test_double_vote_attempt_is_logged(self):
        self.assertTrue(self.post("api_vote", self.mad_booth, uid="AA02", candidate_no=1).json()["ok"])
        self.assertEqual(ScanAlert.objects.count(), 0)               # a normal vote raises no alert
        self.post("api_scan", self.mad_booth, uid="AA02")
        a = ScanAlert.objects.get()
        self.assertEqual(a.kind, "DOUBLE_VOTE")
        self.assertEqual(a.voter, self.kavya)

    def test_machine_retry_is_not_logged_twice(self):
        self.post("api_scan", self.mad_booth, uid="DEADBEEF")
        self.post("api_scan", self.mad_booth, uid="DEADBEEF")
        self.assertEqual(ScanAlert.objects.count(), 1)

    def test_admin_home_shows_red_alert(self):
        boss = User.objects.create_user("boss", password="pw12345", is_staff=True, is_superuser=True)
        self.post("api_vote", self.mad_booth, uid="AA02", candidate_no=1)
        self.post("api_scan", self.mad_booth, uid="AA02")
        self.client.force_login(boss)
        r = self.client.get(reverse("admin:index"))
        self.assertContains(r, "double-vote attempt")
        data = self.client.get(reverse("booth_turnout_data")).json()
        self.assertEqual(data["alerts"]["double"], 1)

    def test_alert_page_and_resolve_action(self):
        boss = User.objects.create_user("boss", password="pw12345", is_staff=True, is_superuser=True)
        self.post("api_scan", self.mad_booth, uid="DEADBEEF")
        self.client.force_login(boss)
        self.assertEqual(self.client.get(reverse("admin:voting_scanalert_changelist")).status_code, 200)
        a = ScanAlert.objects.get()
        self.client.post(reverse("admin:voting_scanalert_changelist"),
                         {"action": "mark_resolved", "_selected_action": [a.pk]})
        a.refresh_from_db()
        self.assertTrue(a.resolved)
        self.assertTrue(AdminActivity.objects.filter(action="Resolved scan alerts").exists())


class AdminActivityTests(BaseCase):
    def test_approval_is_logged_with_admin_name(self):
        boss = User.objects.create_user("boss", password="pw12345", is_staff=True, is_superuser=True)
        user = User.objects.create_user("NEW1", password="pw12345")
        voter = Voter.objects.create(
            user=user, voter_id="NEW1", name="New Voter", phone="9876543210", address="addr",
            constituency=self.mad_c, date_of_birth=date(2000, 1, 1), registration_status="pending",
        )
        self.client.force_login(boss)
        self.client.post(reverse("admin:voting_voter_changelist"),
                         {"action": "approve_registrations", "_selected_action": [voter.pk]})
        voter.refresh_from_db()
        self.assertEqual(voter.registration_status, "approved")
        log = AdminActivity.objects.get(action="Approved voter registration")
        self.assertEqual(log.username, "boss")
        self.assertIn("New Voter", log.target)

    def test_activity_log_is_read_only(self):
        boss = User.objects.create_user("boss", password="pw12345", is_staff=True, is_superuser=True)
        self.client.force_login(boss)
        self.assertEqual(self.client.get(reverse("admin:voting_adminactivity_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:voting_adminactivity_add")).status_code, 403)


class LanguageSwitchTests(BaseCase):
    def test_default_is_english(self):
        r = self.client.get(reverse("home"))
        self.assertContains(r, "How to vote")
        self.assertContains(r, 'lang="en"')

    def test_tamil_switch_translates_and_switches_back(self):
        self.client.get(reverse("set_language", args=["ta"]))
        r = self.client.get(reverse("home"))
        self.assertContains(r, 'lang="ta"')
        self.assertContains(r, "வாக்களிக்கும் முறை")
        self.assertNotContains(r, ">How to vote<")
        self.client.get(reverse("set_language", args=["en"]))
        self.assertContains(self.client.get(reverse("home")), ">How to vote<")

    def test_register_page_translated(self):
        self.client.get(reverse("set_language", args=["ta"]))
        r = self.client.get(reverse("register"))
        self.assertContains(r, "அடிப்படை விவரங்கள்")
        self.assertContains(r, "முழு பெயர்")

    def test_admin_and_api_stay_english(self):
        boss = User.objects.create_user("boss", password="pw12345", is_staff=True, is_superuser=True)
        self.client.force_login(boss)
        self.client.get(reverse("set_language", args=["ta"]))
        self.assertContains(self.client.get(reverse("admin:index")), "Live booth turnout")
        r = self.post("api_scan", self.mad_booth, uid="DEADBEEF").json()
        self.assertEqual(r["code"], "UNKNOWN_CARD")

    def test_open_redirect_is_blocked(self):
        r = self.client.get(reverse("set_language", args=["ta"]) + "?next=https://evil.example/")
        self.assertEqual(r["Location"], "/")
        r = self.client.get(reverse("set_language", args=["ta"]) + "?next=/how-to-vote/")
        self.assertEqual(r["Location"], "/how-to-vote/")
