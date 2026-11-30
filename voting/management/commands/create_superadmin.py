from getpass import getpass

from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError

from voting.superadmin import GROUP


class Command(BaseCommand):
    help = "Create (or reset the password of) the control-room super admin account."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, **opts):
        name = opts["username"]
        existing = User.objects.filter(username=name).first()
        if existing and (existing.is_staff or existing.is_superuser or hasattr(existing, "voter")):
            raise CommandError("That username belongs to an admin or a voter. Choose a different username.")
        pw1 = getpass("Password: ")
        pw2 = getpass("Password (again): ")
        if not pw1 or pw1 != pw2:
            raise CommandError("Passwords are empty or do not match.")
        user = existing or User(username=name)
        user.is_staff = False
        user.is_superuser = False
        user.set_password(pw1)
        user.save()
        user.groups.add(Group.objects.get_or_create(name=GROUP)[0])
        self.stdout.write(self.style.SUCCESS(f"Super admin '{name}' is ready."))
