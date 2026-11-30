import json
from io import StringIO

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import Booth, Candidate, Constituency, Vote, VoteLog, Voter
from .superadmin import GROUP


class DemoCommandTests(TestCase):
    def setUp(self):
        call_command("demo_setup", stdout=StringIO())
        self.booth = Booth.objects.get(name="Madurai Demo Booth")

    def api(self, name, **extra):
        payload = {"booth_id": self.booth.id, "key": self.booth.device_key, **extra}
        return self.client.post(reverse(name), json.dumps(payload), content_type="application/json").json()

    def test_setup_creates_demo_data_and_is_repeatable(self):
        def counts():
            return (
                Constituency.objects.filter(name__in=["Madurai Central", "Madurai East", "T Nagar"]).count(),
                Candidate.objects.filter(constituency__name__in=["Madurai Central", "Madurai East", "T Nagar"]).count(),
                Voter.objects.filter(voter_id__startswith="DEM").count(),
            )

        self.assertEqual(counts(), (3, 9, 6))
        call_command("demo_setup", stdout=StringIO())
        self.assertEqual(counts(), (3, 9, 6))

    def test_demo_voting_and_reset(self):
        self.assertTrue(self.api("api_scan", uid="DEMO0001")["ok"])
        self.assertTrue(self.api("api_vote", uid="DEMO0001", candidate_no=1)["ok"])
        # the outstation voter from Chennai votes at the Madurai booth
        self.assertTrue(self.api("api_vote", uid="DEMO0005", candidate_no=2)["ok"])
        self.assertTrue(Vote.objects.filter(outstation=True).exists())
        # the other Chennai voter has no outstation request
        self.assertEqual(self.api("api_scan", uid="DEMO0006")["code"], "WRONG_BOOTH")
        self.assertEqual(self.api("api_scan", uid="DEMO0001")["code"], "ALREADY_VOTED")

        call_command("demo_reset", yes=True, stdout=StringIO())
        self.assertEqual(Vote.objects.count(), 0)
        self.assertEqual(VoteLog.objects.count(), 0)
        self.assertTrue(self.api("api_scan", uid="DEMO0001")["ok"])

    def test_nextday_opens_and_undo_closes_super_admin_login(self):
        sa = User.objects.create_user("sa", password="pw12345")
        sa.groups.add(Group.objects.get_or_create(name=GROUP)[0])
        creds = {"username": "sa", "password": "pw12345"}

        r = self.client.post(reverse("superadmin_login"), creds)
        self.assertEqual(r.status_code, 200)            # election day: closed

        call_command("demo_nextday", stdout=StringIO())
        r = self.client.post(reverse("superadmin_login"), creds)
        self.assertRedirects(r, reverse("control_room"))

        self.client.logout()
        call_command("demo_nextday", undo=True, stdout=StringIO())
        r = self.client.post(reverse("superadmin_login"), creds)
        self.assertEqual(r.status_code, 200)
