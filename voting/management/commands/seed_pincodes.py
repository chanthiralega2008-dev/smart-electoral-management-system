"""python manage.py seed_pincodes -> demo PIN codes for every constituency (replace with real ones in Admin > Pincodes)."""
from django.core.management.base import BaseCommand

from voting.models import Constituency, Pincode

BASE = {"Chennai": 600001, "Madurai": 625001, "Coimbatore": 641001, "Virudhunagar": 626001}
PER_CONSTITUENCY = 3


class Command(BaseCommand):
    help = "Create demo PIN codes (3 per constituency) so the registration form can choose constituency and booth."

    def handle(self, *args, **options):
        made = 0
        for dist, base in BASE.items():
            consts = Constituency.objects.filter(district__name=dist).order_by("name")
            for i, c in enumerate(consts):
                for k in range(PER_CONSTITUENCY):
                    code = str(base + i * PER_CONSTITUENCY + k)
                    _, new = Pincode.objects.update_or_create(code=code, defaults={"constituency": c, "area": f"{c.name} area {k + 1}"})
                    made += new
                    self.stdout.write(f"{code} -> {c.name}")
        self.stdout.write(self.style.SUCCESS(f"Done. {made} new PIN codes."))
