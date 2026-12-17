"""python manage.py import_voters  -> adds voters (approved, with face photo) from voters_import/voters.csv.

CSV columns: name, gender (M/F), date_of_birth (YYYY-MM-DD), phone, address, pincode, constituency, photo, rfid_uid, password
Photos go in voters_import/photos/ (file name = the 'photo' column). Only name, phone, address are required.
Run it again safely: a voter with the same name + phone is skipped.
After this, open /face-batch/ as admin once so the browser makes the face patterns."""
import csv
from datetime import date
from pathlib import Path

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from voting.facephoto import image_ext
from voting.models import Booth, Constituency, Voter
from voting.services import get_active_election


class Command(BaseCommand):
    help = "Import voters with face photos from voters_import/voters.csv"

    def add_arguments(self, parser):
        parser.add_argument("--dir", default="voters_import", help="folder with voters.csv and photos/")

    def handle(self, *args, **opts):
        base = Path(opts["dir"])
        csv_path = base / "voters.csv"
        if not csv_path.exists():
            raise CommandError(f"{csv_path} not found")
        election = get_active_election()
        made = skipped = no_photo = 0
        counters = {}
        with open(csv_path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        with transaction.atomic():
            for n, row in enumerate(rows, start=2):
                row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
                name, phone, address = row.get("name", ""), row.get("phone", ""), row.get("address", "")
                if not (name and phone and address):
                    raise CommandError(f"Row {n}: name, phone and address are required")
                if Voter.objects.filter(name=name, phone=phone).exists():
                    skipped += 1
                    continue
                const = None
                if row.get("constituency"):
                    const = Constituency.objects.filter(name__iexact=row["constituency"]).first()
                    if const is None:
                        names = ", ".join(Constituency.objects.values_list("name", flat=True))
                        raise CommandError(f"Row {n}: constituency '{row['constituency']}' not found. Available: {names}")
                dob = None
                if row.get("date_of_birth"):
                    try:
                        dob = date.fromisoformat(row["date_of_birth"])
                    except ValueError:
                        raise CommandError(f"Row {n}: date_of_birth must be YYYY-MM-DD")
                vid = Voter.generate_voter_id()
                user = User.objects.create_user(username=vid, password=row.get("password") or "demo123")
                voter = Voter(
                    user=user, voter_id=vid, name=name, phone=phone, address=address,
                    pincode=row.get("pincode", ""), constituency=const, date_of_birth=dob,
                    gender=row.get("gender", "")[:1].upper(), registration_status="approved",
                    registration_type="new", rfid_uid=row.get("rfid_uid") or None,
                )
                if const is not None:
                    booths = list(Booth.objects.filter(constituency=const).order_by("name"))
                    if booths:
                        i = counters.get(const.pk, 0)
                        voter.booth = booths[i % len(booths)]
                        counters[const.pk] = i + 1
                voter.save()
                photo_name = row.get("photo", "")
                path = base / "photos" / photo_name if photo_name else None
                if path is not None and path.exists():
                    raw = path.read_bytes()
                    ext = image_ext(raw)
                    if ext is None or len(raw) > 2 * 1024 * 1024:
                        self.stdout.write(self.style.WARNING(f"Row {n}: {photo_name} must be JPG/PNG under 2 MB - skipped photo"))
                        no_photo += 1
                    else:
                        voter.photo.save(f"{vid}.{ext}", ContentFile(raw), save=False)
                        voter.photo_status = "approved"
                        voter.photo_election = election
                        voter.photo_uploaded_at = timezone.now()
                        voter.photo_note = "Imported"
                        voter.save()
                else:
                    no_photo += 1
                    self.stdout.write(self.style.WARNING(f"Row {n}: no photo file for {name}"))
                made += 1
                self.stdout.write(f"  {vid}  {name}  {const.name if const else '-'}")
        self.stdout.write(self.style.SUCCESS(f"Added {made}, skipped {skipped} (already there), without photo {no_photo}."))
        self.stdout.write("Next: login as admin, open /face-batch/ and wait until every photo shows OK.")
