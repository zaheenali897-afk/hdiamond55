"""
Apply database migrations safely during a deploy.

    python manage.py migrate_safely

- On PostgreSQL it first takes a database "advisory lock", so two servers/instances starting at the same time
  can never run migrations at once (the second one waits, then finds nothing left to do).
- It never deletes, resets or recreates the database: it only runs the normal, additive `migrate`.
- Any error stops the deploy with a non-zero exit code and the full message in the log — nothing is hidden,
  and the platform keeps the previous version online.
"""
import time

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, connections
from django.db.migrations.executor import MigrationExecutor

LOCK_ID = 0x4844_4941  # "HDIA": any constant number shared by every instance of this site


class Command(BaseCommand):
    help = "Run `migrate` once, protected by a PostgreSQL advisory lock (safe with several instances)."

    def add_arguments(self, parser):
        parser.add_argument("--lock-timeout", type=int, default=300,
                            help="Seconds to wait for another instance that is migrating (default 300).")

    def handle(self, *args, lock_timeout=300, **opts):
        connection = connections[DEFAULT_DB_ALIAS]
        try:
            connection.ensure_connection()
        except Exception as exc:  # noqa: BLE001 - re-raised as a clear deploy error
            raise CommandError(f"Cannot connect to the database ({type(exc).__name__}: {exc}). "
                               "Check DATABASE_URL. Nothing was changed.") from exc

        locked = False
        if connection.vendor == "postgresql":
            deadline = time.monotonic() + lock_timeout
            with connection.cursor() as cursor:
                while True:
                    cursor.execute("SELECT pg_try_advisory_lock(%s)", [LOCK_ID])
                    if cursor.fetchone()[0]:
                        locked = True
                        break
                    if time.monotonic() > deadline:
                        raise CommandError("Another instance has been migrating for too long; giving up. "
                                           "Nothing was changed by this instance.")
                    self.stdout.write("Another instance is migrating; waiting…")
                    time.sleep(3)
        try:
            executor = MigrationExecutor(connection)
            plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
            if not plan:
                self.stdout.write(self.style.SUCCESS("Database is up to date (no migrations to apply)."))
                return
            self.stdout.write(f"Applying {len(plan)} migration(s)…")
            call_command("migrate", interactive=False, verbosity=1, stdout=self.stdout)
            self.stdout.write(self.style.SUCCESS("Migrations applied."))
        finally:
            if locked:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_advisory_unlock(%s)", [LOCK_ID])
