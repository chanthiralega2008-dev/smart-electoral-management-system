from django.test import TestCase

from .aadhaarcheck import attach, clean_check, lines, short
from .models import Voter


class AadhaarCheckTests(TestCase):
    def test_clean_accepts_good_values(self):
        c = clean_check('{"read": true, "pin_found": true, "pin_match": true, "addr_score": 80, "face_distance": 0.41}')
        self.assertEqual(c, {"read": True, "pin_found": True, "pin_match": True, "addr_score": 80, "face_distance": 0.41})

    def test_clean_rejects_junk(self):
        self.assertEqual(clean_check(""), {})
        self.assertEqual(clean_check("not json"), {})
        self.assertEqual(clean_check("[1,2]"), {})
        c = clean_check('{"pin_match": "yes", "addr_score": 500, "face_distance": -1, "extra": "<script>"}')
        self.assertEqual((c["pin_match"], c["addr_score"], c["face_distance"]), (None, None, None))
        self.assertNotIn("extra", c)

    def test_summary(self):
        good = {"read": True, "pin_found": True, "pin_match": True, "addr_score": 90, "face_distance": 0.4}
        bad = dict(good, face_distance=0.9)
        self.assertEqual(short(good), "ok")
        self.assertEqual(short(bad), "check")
        self.assertEqual(short({}), "none")
        self.assertTrue(any("does NOT match" in t for t, ok in lines(bad)))

    def test_attach_saves_on_voter(self):
        v = Voter.objects.create(voter_id="AAC0000001", name="A", phone="9876500000", address="x")
        attach(v, '{"pin_match": false, "pin_found": true, "addr_score": 20}')
        v.refresh_from_db()
        self.assertIs(v.aadhaar_check["pin_match"], False)
        attach(v, "garbage")                       # a bad value never erases the saved result
        v.refresh_from_db()
        self.assertEqual(v.aadhaar_check["addr_score"], 20)
