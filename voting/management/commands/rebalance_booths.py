"""python manage.py rebalance_booths [--capacity 1200] -> split voters evenly over the booths of each constituency."""
from django.core.management.base import BaseCommand

from voting.rules import rebalance


class Command(BaseCommand):
    help = "Spread voters evenly over booths. Opens a new booth when a booth would exceed the capacity."

    def add_arguments(self, parser):
        parser.add_argument("--capacity", type=int, default=None, help="Maximum voters per booth (default from settings, 1200)")

    def handle(self, *args, **opts):
        for name, voters, booths in rebalance(opts["capacity"]):
            self.stdout.write(f"{name}: {voters} voters over {booths} booth(s)")
        self.stdout.write(self.style.SUCCESS("Booths balanced."))
