from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import ChangeRequest, Constituency, District, Election, Notification, Voter


class RejectReasonCase(TestCase):
    def setUp(self):
        self.d = District.objects.create(name="Madurai")
        self.c = Constituency.objects.create(name="Madurai Central", district=self.d)
        Election.objects.create(name="E", vote_date=timezone.localdate() + timedelta(days=45), is_active=True)
        user = User.objects.create_user(username="V1", password="Str0ng-pass-99", email="v1@example.com")
        self.voter = Voter.objects.create(user=user, voter_id="V1", name="V One", phone="9000000001", address="a",
                                          constituency=self.c, date_of_birth=date(2000, 1, 1),
                                          registration_status="pending")
        User.objects.create_superuser(username="boss", password="Str0ng-pass-99", email="b@example.com")
        self.client.login(username="boss", password="Str0ng-pass-99")

    def test_registration_reject_asks_for_reason_then_sends_it(self):
        url = reverse("admin:voting_voter_changelist")
        data = {"action": "reject_registrations", "_selected_action": [self.voter.pk]}
        resp = self.client.post(url, data)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Reject and send reason")
        self.voter.refresh_from_db()
        self.assertEqual(self.voter.registration_status, "pending")
        # empty reason is refused
        resp = self.client.post(url, {**data, "apply": "1", "reason": ""})
        self.voter.refresh_from_db()
        self.assertEqual(self.voter.registration_status, "pending")
        # with a reason it is rejected and the reason is sent
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(url, {**data, "apply": "1", "reason": "Aadhaar photo is not readable."})
        self.voter.refresh_from_db()
        self.assertEqual(self.voter.registration_status, "rejected")
        self.assertEqual(self.voter.registration_note, "Aadhaar photo is not readable.")
        self.assertTrue(Notification.objects.filter(voter=self.voter, message__contains="Aadhaar photo is not readable.").exists())
        self.assertTrue(any("Aadhaar photo is not readable." in m.body for m in mail.outbox))

    def test_change_request_reject_includes_reason(self):
        cr = ChangeRequest.objects.create(voter=self.voter, kind="name", new_value="New Name")
        with self.captureOnCommitCallbacks(execute=True):
            cr.reject("Proof is missing.")
        note = Notification.objects.filter(voter=self.voter).latest("id")
        self.assertIn("Reason: Proof is missing.", note.message)
        self.assertTrue(any("Proof is missing." in m.body for m in mail.outbox))

    def test_change_request_form_needs_reason_to_reject(self):
        from .admin import ChangeRequestAdminForm

        cr = ChangeRequest.objects.create(voter=self.voter, kind="name", new_value="New Name")
        form = ChangeRequestAdminForm({"status": "rejected", "admin_note": ""}, instance=cr)
        self.assertFalse(form.is_valid())
        self.assertIn("admin_note", form.errors)
