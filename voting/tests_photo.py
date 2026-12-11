import base64
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import facephoto
from .models import Constituency, District, Election, Pincode, Voter
from .rules import photo_state

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 40


def data_url(raw=JPEG):
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode()


def pattern(v=0.1):
    return [v] * 128


class PhotoCase(TestCase):
    def setUp(self):
        self.d = District.objects.create(name="Madurai")
        self.c = Constituency.objects.create(name="Madurai Central", district=self.d)
        Pincode.objects.create(code="625001", constituency=self.c)
        self.election = Election.objects.create(name="E1", vote_date=timezone.localdate() + timedelta(days=45), is_active=True)
        self.v = self.make("P1")

    def make(self, vid):
        user = User.objects.create_user(username=vid, password="Str0ng-pass-99")
        return Voter.objects.create(user=user, voter_id=vid, name=vid, phone="9000000001", address="a", pincode="625001",
                                    constituency=self.c, date_of_birth=date(2000, 1, 1), registration_status="approved")

    def test_clean_patterns(self):
        import json
        self.assertEqual(len(facephoto.clean_patterns(json.dumps([pattern()]))), 1)
        self.assertEqual(facephoto.clean_patterns("nope"), [])
        self.assertEqual(facephoto.clean_patterns(json.dumps([[1, 2, 3]])), [])
        self.assertEqual(facephoto.clean_patterns(json.dumps([])), [])

    def test_state_flow(self):
        self.assertEqual(photo_state(self.v, self.election)["state"], "needed")
        import json
        ok, _ = facephoto.save_photo(self.v, self.election, data_url=data_url(), patterns_text=json.dumps([pattern()]))
        self.assertTrue(ok)
        self.v.refresh_from_db()
        self.assertEqual(photo_state(self.v, self.election)["state"], "pending")
        self.v.photo_status = "approved"
        self.v.save()
        self.assertEqual(photo_state(self.v, self.election)["state"], "approved")
        e2 = Election.objects.create(name="E2", vote_date=timezone.localdate() + timedelta(days=500))
        self.assertEqual(photo_state(self.v, e2)["state"], "update")

    def test_bad_image_refused(self):
        ok, msg = facephoto.save_photo(self.v, self.election, data_url=data_url(b"not an image"))
        self.assertFalse(ok)
        ok, msg = facephoto.save_photo(self.v, self.election)
        self.assertFalse(ok)

    def test_duplicate_face_flagged(self):
        import json
        other = self.make("P2")
        facephoto.save_photo(other, self.election, data_url=data_url(), patterns_text=json.dumps([pattern(0.1)]))
        facephoto.save_photo(self.v, self.election, data_url=data_url(), patterns_text=json.dumps([pattern(0.1)]))
        self.v.refresh_from_db()
        self.assertIn("P2", self.v.photo_note)

    def test_upload_page(self):
        import json
        self.client.login(username="P1", password="Str0ng-pass-99")
        self.assertEqual(self.client.get(reverse("photo_upload")).status_code, 200)
        resp = self.client.post(reverse("photo_upload"), {"photo_data": data_url(), "face_patterns": json.dumps([pattern()])})
        self.assertRedirects(resp, reverse("dashboard"))
        self.v.refresh_from_db()
        self.assertEqual(self.v.photo_status, "pending")
        self.assertTrue(self.v.photo)

    def test_upload_closed_after_freeze(self):
        self.election.vote_date = timezone.localdate() + timedelta(days=5)
        self.election.save()
        self.client.login(username="P1", password="Str0ng-pass-99")
        resp = self.client.post(reverse("photo_upload"), {"photo_data": data_url()})
        self.assertRedirects(resp, reverse("dashboard"))
        self.v.refresh_from_db()
        self.assertEqual(self.v.photo_status, "none")

    def test_dashboard_shows_banner(self):
        self.client.login(username="P1", password="Str0ng-pass-99")
        resp = self.client.get(reverse("dashboard"))
        self.assertContains(resp, "Upload your photo")
