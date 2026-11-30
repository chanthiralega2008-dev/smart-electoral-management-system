from django.test import TestCase

from .guess import guess_constituency
from .models import Constituency, District, Voter


class GuessConstituencyTests(TestCase):
    def setUp(self):
        mdu = District.objects.create(name="Madurai")
        cbe = District.objects.create(name="Coimbatore")
        self.east = Constituency.objects.create(name="Madurai East", district=mdu)
        self.central = Constituency.objects.create(name="Madurai Central", district=mdu)
        self.single = Constituency.objects.create(name="Pollachi", district=cbe)

    def test_constituency_name_wins(self):
        c, _ = guess_constituency("12, Main St, Madurai East, Tamil Nadu")
        self.assertEqual(c, self.east)

    def test_district_with_many_constituencies_is_not_guessed(self):
        c, _ = guess_constituency("5 Temple Road, Madurai 625001")
        self.assertIsNone(c)

    def test_single_constituency_district(self):
        c, _ = guess_constituency("7 Gandhi Nagar, Coimbatore")
        self.assertEqual(c, self.single)

    def test_new_pending_voter_gets_guess_and_stays_pending(self):
        v = Voter.objects.create(voter_id="ABC1234567", name="T", phone="9876543210",
                                 address="Anna Nagar, Madurai Central", registration_status="pending")
        v.refresh_from_db()
        self.assertEqual(v.constituency, self.central)
        self.assertEqual(v.registration_status, "pending")
        self.assertIn("Auto-guessed", v.registration_note)
