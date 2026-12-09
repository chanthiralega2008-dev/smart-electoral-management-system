from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from .forms import ChangeRequestForm
from .models import Booth, ChangeRequest, Constituency, District, Election, Pincode, Voter
from .rules import assign_booth, auto_assign, rebalance, roll_status


def pdf():
    return SimpleUploadedFile("a.pdf", b"%PDF-1.4 test", content_type="application/pdf")


class AutoAssignCase(TestCase):
    def setUp(self):
        self.d = District.objects.create(name="Madurai")
        self.c1 = Constituency.objects.create(name="Madurai Central", district=self.d)
        self.c2 = Constituency.objects.create(name="Madurai East", district=self.d)
        Pincode.objects.create(code="625001", constituency=self.c1)
        Pincode.objects.create(code="625002", constituency=self.c2)
        self.b1 = Booth.objects.create(name="C B1", district=self.d, constituency=self.c1)
        self.b2 = Booth.objects.create(name="E B1", district=self.d, constituency=self.c2)
        self.election = Election.objects.create(name="T", vote_date=timezone.localdate() + timedelta(days=45), is_active=True)

    def voter(self, n, pin="625001", **kw):
        d = dict(voter_id=f"V{n}", name=f"Voter {n}", phone=f"90000000{n:02d}", address="a", pincode=pin,
                 date_of_birth=date(2000, 1, 1), registration_status="pending",
                 aadhaar_card=pdf(), tenth_marksheet=pdf())
        d.update(kw)
        return Voter.objects.create(**d)

    def test_pincode_chooses_constituency_and_booth(self):
        v = self.voter(1)
        self.assertTrue(auto_assign(v))
        v.refresh_from_db()
        self.assertEqual((v.constituency, v.booth), (self.c1, self.b1))

    def test_approval_gives_unique_rfid_code(self):
        a, b = self.voter(1), self.voter(2)
        a.approve_registration(); b.approve_registration()
        self.assertEqual(len(a.rfid_uid), 8)
        self.assertNotEqual(a.rfid_uid, b.rfid_uid)
        self.assertEqual(a.registration_status, "approved")

    def test_missing_proof_blocks_approval(self):
        v = self.voter(1, tenth_marksheet="")
        with self.assertRaises(ValueError):
            v.approve_registration()

    def test_duplicate_application_blocked(self):
        self.voter(1).approve_registration()
        dup = self.voter(2, name="Voter 1", phone="9000000001")
        with self.assertRaises(ValueError):
            dup.approve_registration()

    @override_settings(BOOTH_CAPACITY=2)
    def test_booth_splits_when_full(self):
        for n in range(1, 6):
            v = self.voter(n)
            auto_assign(v)
        counts = sorted(Voter.objects.filter(constituency=self.c1).values_list("booth", flat=True))
        self.assertEqual(Booth.objects.filter(constituency=self.c1).count(), 3)   # 5 voters, 2 per booth
        for b in Booth.objects.filter(constituency=self.c1):
            self.assertLessEqual(b.assigned_voters.count(), 2)

    @override_settings(BOOTH_CAPACITY=2)
    def test_rebalance_command_logic(self):
        for n in range(1, 6):
            self.voter(n, constituency=self.c1, booth=self.b1)
        rebalance(2)
        for b in Booth.objects.filter(constituency=self.c1):
            self.assertLessEqual(b.assigned_voters.count(), 2)

    def test_roll_freeze_12_days(self):
        self.assertTrue(roll_status()["open"])
        self.election.vote_date = timezone.localdate() + timedelta(days=11)
        self.election.save()
        self.assertFalse(roll_status()["open"])
        self.election.vote_date = timezone.localdate() + timedelta(days=12)
        self.election.save()
        self.assertTrue(roll_status()["open"])

    def test_change_request_blocked_after_freeze(self):
        v = self.voter(1); v.approve_registration()
        self.election.vote_date = timezone.localdate() + timedelta(days=5)
        self.election.save()
        form = ChangeRequestForm({"kind": "name", "new_value": "New Name"}, {"proof": pdf()}, voter=v, mode="profile")
        self.assertFalse(form.is_valid())

    def test_address_change_moves_constituency_and_booth(self):
        v = self.voter(1); v.approve_registration()
        req = ChangeRequest.objects.create(voter=v, kind="address", new_value="New street", new_pincode="625002", proof=pdf())
        req.approve()
        v.refresh_from_db()
        self.assertEqual((v.constituency, v.booth), (self.c2, self.b2))

    def test_unknown_pincode_rejected_in_address_form(self):
        v = self.voter(1); v.approve_registration()
        form = ChangeRequestForm({"kind": "address", "new_value": "X", "new_pincode": "999999"}, {"proof": pdf()}, voter=v, mode="profile")
        self.assertFalse(form.is_valid())
