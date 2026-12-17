import json
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.urls import reverse

from . import facecheck
from .models import AdminActivity, FaceCheck, ScanAlert, VoteLog
from .tests import BaseCase


def pat(v):
    return [v] * 128


class FaceCheckTests(BaseCase):
    def setUp(self):
        super().setUp()
        self.kavya.face_patterns = [pat(0.1)]
        self.kavya.save()

    def scan(self):
        return self.post("api_scan", self.mad_booth, uid="AA02").json()

    def status(self):
        return self.post("api_face_status", self.mad_booth, uid="AA02").json()

    def staff(self):
        User.objects.create_user("officer", password="pw12345", is_staff=True)
        self.client.login(username="officer", password="pw12345")

    def submit(self, check, base, n=4):
        frames = [pat(base)] * n
        return self.client.post(
            reverse("face_verify_submit"), json.dumps({"check_id": check.pk, "frames": frames}),
            content_type="application/json",
        )

    def test_scan_asks_for_face_and_gives_no_candidates(self):
        r = self.scan()
        self.assertTrue(r["ok"])
        self.assertTrue(r["face_required"])
        self.assertNotIn("candidates", r)
        self.assertEqual(FaceCheck.objects.filter(status="pending").count(), 1)

    def test_voter_without_face_pattern_skips_the_check(self):
        r = self.post("api_scan", self.che_booth, uid="AA01").json()
        self.assertTrue(r["ok"])
        self.assertNotIn("face_required", r)
        self.assertEqual(len(r["candidates"]), 3)

    def test_status_pending_then_match_gives_candidates(self):
        self.scan()
        self.assertEqual(self.status()["status"], "pending")
        self.staff()
        check = FaceCheck.objects.get()
        res = self.submit(check, 0.1).json()
        self.assertEqual(res["status"], "match")
        s = self.status()
        self.assertEqual(s["status"], "match")
        self.assertEqual([c["no"] for c in s["candidates"]], [1, 2, 3])

    def test_wrong_face_fails_after_three_tries_and_raises_alert(self):
        self.scan()
        self.staff()
        check = FaceCheck.objects.get()
        self.assertEqual(self.submit(check, 0.9).json()["status"], "pending")
        self.assertEqual(self.submit(check, 0.9).json()["status"], "pending")
        self.assertEqual(self.submit(check, 0.9).json()["status"], "fail")
        s = self.status()
        self.assertEqual(s["status"], "fail")
        self.assertTrue(ScanAlert.objects.filter(code="FACE_FAIL").exists())

    def test_vote_is_refused_without_face_check(self):
        self.scan()
        r = self.post("api_vote", self.mad_booth, uid="AA02", candidate_no=1).json()
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "FACE_REQUIRED")
        self.assertEqual(VoteLog.objects.count(), 0)

    def test_vote_works_after_match(self):
        self.scan()
        self.staff()
        self.submit(FaceCheck.objects.get(), 0.1)
        r = self.post("api_vote", self.mad_booth, uid="AA02", candidate_no=1).json()
        self.assertTrue(r["ok"])
        self.assertEqual(VoteLog.objects.count(), 1)

    def test_override_needs_reason_and_is_logged(self):
        self.scan()
        self.staff()
        check = FaceCheck.objects.get()
        url = reverse("face_verify_override")
        bad = self.client.post(url, json.dumps({"check_id": check.pk, "reason": "ok"}), content_type="application/json")
        self.assertEqual(bad.status_code, 400)
        good = self.client.post(url, json.dumps({"check_id": check.pk, "reason": "Known to the officer"}), content_type="application/json")
        self.assertEqual(good.json()["status"], "override")
        self.assertTrue(AdminActivity.objects.filter(action="Face check override").exists())
        self.assertEqual(self.status()["status"], "match")

    def test_pages_need_staff_login(self):
        self.assertEqual(self.client.get(reverse("face_verify")).status_code, 302)
        self.staff()
        self.assertEqual(self.client.get(reverse("face_verify")).status_code, 200)
        p = self.client.get(reverse("face_verify_pending") + "?booth=%d" % self.mad_booth.pk).json()
        self.assertIsNone(p["pending"])

    def test_new_scan_replaces_old_pending(self):
        self.scan()
        self.scan()
        self.assertEqual(FaceCheck.objects.filter(status="pending").count(), 1)

    def test_bad_frames_refused(self):
        self.scan()
        self.staff()
        check = FaceCheck.objects.get()
        r = self.submit(check, 0.1, n=2)
        self.assertEqual(r.status_code, 400)

    def test_switch_off(self):
        from django.test import override_settings
        with override_settings(FACE_CHECK=False):
            r = self.scan()
        self.assertNotIn("face_required", r)
