"""Pretend it is the day after the election, so the super admin can log in. Votes are kept.

    python manage.py demo_nextday           vote date = yesterday  -> super admin login opens
    python manage.py demo_nextday --undo    vote date = today      -> super admin login closes again
"""
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from voting.services import get_active_election


class Command(BaseCommand):
    help = "Move the active election's vote date to yesterday (or back to today with --undo)."

    def add_arguments(self, parser):
        parser.add_argument("--undo", action="store_true", help="Set the vote date back to today.")

    def handle(self, *args, **opts):
        election = get_active_election()
        if election is None:
            raise CommandError("There is no active election.")
        today = timezone.localdate()
        election.vote_date = today if opts["undo"] else today - timedelta(days=1)
        election.save()
        if opts["undo"]:
            self.stdout.write(self.style.SUCCESS(f"Vote date = {election.vote_date:%d-%m-%Y} (today). Super admin login is CLOSED."))
        else:
            self.stdout.write(self.style.SUCCESS(f"Vote date = {election.vote_date:%d-%m-%Y} (yesterday). Super admin login is OPEN."))
