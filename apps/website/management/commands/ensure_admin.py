"""
Used by the start scripts: if no admin (superuser) exists yet, ask YOU to create one.
The username and password are typed by you — nothing is hard-coded or generated.
"""
import sys

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Prompt for an admin account if none exists yet."

    def handle(self, *args, **opts):
        if get_user_model().objects.filter(is_superuser=True, is_active=True).exists():
            return
        if not sys.stdin.isatty():
            self.stdout.write(self.style.WARNING("No admin account yet. Create one with:  python manage.py createsuperuser"))
            return
        self.stdout.write(self.style.WARNING("\nNo admin account exists yet. Create yours now (you choose the password):\n"))
        call_command("createsuperuser")
