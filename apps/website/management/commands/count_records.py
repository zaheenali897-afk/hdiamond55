"""
Print how many records each table holds — run it before and after moving the database (e.g. SQLite on your
computer -> PostgreSQL on the live site) and compare the two lists; they must be identical.

    python manage.py count_records
"""
from django.apps import apps
from django.core.management.base import BaseCommand

SKIP = {"contenttypes.ContentType", "sessions.Session", "admin.LogEntry", "auth.Permission",
        "customers.LoginThrottle"}


class Command(BaseCommand):
    help = "Count the records of every table (to compare two databases after a move)."

    def handle(self, *args, **opts):
        total = 0
        for model in sorted(apps.get_models(), key=lambda m: m._meta.label):
            if model._meta.label in SKIP:
                continue
            count = model._base_manager.count()
            total += count
            self.stdout.write(f"{model._meta.label:45} {count}")
        self.stdout.write(f"{'TOTAL':45} {total}")
