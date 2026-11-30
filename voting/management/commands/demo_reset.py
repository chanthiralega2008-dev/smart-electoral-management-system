"""Rehearsal reset: delete the votes and vote logs of the active election and set its vote date to today.

    python manage.py demo_reset          (asks for confirmation)
    python manage.py demo_reset --yes
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from voting.models import Vote, VoteLog
from voting.services import get_active_election


class Command(BaseCommand):
    help = "Delete all votes of the active election and set its vote date to today."

    def add_arguments(self, parser):
        parser.add_argument("--yes", action="store_true", help="Do not ask for confirmation.")

    def handle(self, *args, **opts):
        election = get_active_election()
        if election is None:
            raise CommandError("There is no active election.")
        if not opts["yes"]:
            answer = input(f"Delete ALL votes of '{election.name}' and set the vote date to today? Type yes: ")
            if answer.strip().lower() != "yes":
                self.stdout.write("Cancelled.")
                return
        with transaction.atomic():
            votes = Vote.objects.filter(election=election).delete()[0]
            logs = VoteLog.objects.filter(election=election).delete()[0]
            election.vote_date = timezone.localdate()
            election.save()
        self.stdout.write(self.style.SUCCESS(
            f"Reset done: {votes} vote(s) and {logs} vote log(s) deleted. "
            f"Vote date = {election.vote_date:%d-%m-%Y} (today). Super admin login is closed."))
