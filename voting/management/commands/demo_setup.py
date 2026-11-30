"""Create (or refresh) the demo data: 1 election, 3 constituencies, 9 candidates, 1 booth, 6 voters.

    python manage.py demo_setup
    python manage.py demo_setup --uids 04A1B2C3,0B9C8D7E,...     (your real RFID card UIDs, in voter order)

Safe to run again: it updates the same records instead of duplicating them.
"""
from datetime import date

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from voting.models import Booth, Candidate, Constituency, District, Election, TempVotingRequest, Voter

PASSWORD = "demo1234"
BOOTH_NAME = "Madurai Demo Booth"
ELECTION_NAME = "Demo Election 2026"

CONSTITUENCIES = [("Madurai", "Madurai Central"), ("Madurai", "Madurai East"), ("Chennai", "T Nagar")]

CANDIDATES = {
    "Madurai Central": [("Karthik Raja", "Progress Party"), ("Meena Devi", "People's Forum"), ("Suresh Babu", "Citizens Front")],
    "Madurai East": [("Anitha Selvam", "Progress Party"), ("Rajesh Kumar", "People's Forum"), ("Divya Lakshmi", "Citizens Front")],
    "T Nagar": [("Prakash Nair", "Progress Party"), ("Kavitha Rani", "People's Forum"), ("Mohan Das", "Citizens Front")],
}

# voter id, name, constituency, gender
VOTERS = [
    ("DEM0000001", "Arun Kumar", "Madurai Central", "M"),
    ("DEM0000002", "Priya Devi", "Madurai Central", "F"),
    ("DEM0000003", "Karthika S", "Madurai East", "F"),
    ("DEM0000004", "Vignesh R", "Madurai East", "M"),
    ("DEM0000005", "Lakshmi N", "T Nagar", "F"),   # outstation: approved to vote in Madurai
    ("DEM0000006", "Ramesh P", "T Nagar", "M"),    # stays in Chennai: "Wrong district" at the Madurai booth
]


class Command(BaseCommand):
    help = "Create or refresh the demo election, constituencies, candidates, booth and voters."

    def add_arguments(self, parser):
        parser.add_argument("--uids", default="", help="Comma separated RFID card UIDs for the 6 voters, in order.")

    def handle(self, *args, **opts):
        uids = [u.replace(" ", "").upper() for u in opts["uids"].split(",") if u.strip()]
        if len(uids) > len(VOTERS):
            raise CommandError(f"Give at most {len(VOTERS)} UIDs.")
        uids += [f"DEMO{i:04d}" for i in range(len(uids) + 1, len(VOTERS) + 1)]

        districts = {n: District.objects.get_or_create(name=n)[0] for n in ("Madurai", "Chennai")}
        consts = {}
        for dist, name in CONSTITUENCIES:
            consts[name] = Constituency.objects.get_or_create(name=name, defaults={"district": districts[dist]})[0]
            for i, (cname, party) in enumerate(CANDIDATES[name], start=1):
                Candidate.objects.update_or_create(
                    constituency=consts[name], number=i, defaults={"name": cname, "party": party}
                )

        election, _ = Election.objects.update_or_create(
            name=ELECTION_NAME, defaults={"vote_date": timezone.localdate(), "is_active": True}
        )
        Election.objects.exclude(pk=election.pk).update(is_active=False)

        booth, _ = Booth.objects.get_or_create(name=BOOTH_NAME, district=districts["Madurai"])

        for (vid, name, cname, gender), uid in zip(VOTERS, uids):
            clash = Voter.objects.filter(rfid_uid=uid).exclude(voter_id=vid).first()
            if clash:
                raise CommandError(f"RFID UID {uid} already belongs to {clash.voter_id}. Use a different UID.")
            user, created = User.objects.get_or_create(username=vid)
            if created:
                user.set_password(PASSWORD)
                user.save()
            Voter.objects.update_or_create(
                voter_id=vid,
                defaults={
                    "user": user, "name": name, "phone": "9000000000", "address": "Demo address",
                    "constituency": consts[cname], "rfid_uid": uid, "date_of_birth": date(2000, 1, 1),
                    "gender": gender, "registration_status": "approved",
                },
            )

        outstation = Voter.objects.get(voter_id="DEM0000005")
        req, _ = TempVotingRequest.objects.get_or_create(
            voter=outstation, election=election,
            defaults={"destination_district": districts["Madurai"], "temp_address": "Demo hostel, Madurai", "proof": ""},
        )
        if req.status != "approved":
            try:
                req.approve("Demo")
            except ValueError as exc:
                raise CommandError(str(exc))

        out = self.stdout.write
        out(self.style.SUCCESS("Demo data is ready."))
        out(f"Election : {election.name}, vote date {election.vote_date:%d-%m-%Y} (active)")
        out(f"Booth    : {booth.name}  ID = {booth.id}   Device key = {booth.device_key}")
        out("           Put this ID and key in the ESP32 firmware.")
        out("")
        out(f"{'Voter ID':<12}{'Name':<14}{'Constituency':<17}{'RFID UID':<12}Note")
        notes = {"DEM0000005": "Chennai voter, outstation approved -> votes in Madurai",
                 "DEM0000006": "Chennai voter -> 'Wrong district' at the Madurai booth"}
        for (vid, name, cname, _g), uid in zip(VOTERS, uids):
            out(f"{vid:<12}{name:<14}{cname:<17}{uid:<12}{notes.get(vid, '')}")
        out(f"Voter login password for all demo voters: {PASSWORD}")
