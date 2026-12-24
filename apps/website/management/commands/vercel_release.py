"""
Release step of the Vercel build (pyproject.toml › [tool.vercel.scripts] build).

    python manage.py vercel_release

Vercel has no separate release step, so the build does it, before the new version goes online:
1. Production builds only. Preview builds never touch the database.
2. Nothing to migrate: done.
3. Otherwise every table is first copied, in one transaction, into a new private schema of the SAME database
   (backup_YYYYMMDD_HHMMSS). It is not reachable from the website and needs the database password.
4. Then `migrate_safely` runs. Any error stops the build, and the version that is online stays online.

Restore one table (psql or the Neon SQL editor):   INSERT INTO public.<table> SELECT * FROM backup_….<table>;
Remove an old backup when you no longer need it:   DROP SCHEMA backup_… CASCADE;
"""
import os

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone


def backup_tables():
    """Copy every table of the current schema into a new schema. Returns (schema name, tables, rows)."""
    name = f"backup_{timezone.now():%Y%m%d_%H%M%S}"
    q, rows = connection.ops.quote_name, 0
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")  # all tables as of one moment
        cursor.execute("SELECT current_schema()")
        source = cursor.fetchone()[0]
        cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname = %s ORDER BY tablename", [source])
        tables = [row[0] for row in cursor.fetchall()]
        cursor.execute(f"CREATE SCHEMA {q(name)}")
        for table in tables:
            cursor.execute(f"CREATE TABLE {q(name)}.{q(table)} AS TABLE {q(source)}.{q(table)}")
            cursor.execute(f"SELECT (SELECT count(*) FROM {q(source)}.{q(table)}), (SELECT count(*) FROM {q(name)}.{q(table)})")
            original, copied = cursor.fetchone()
            if original != copied:
                raise CommandError(f"Backup of {table} is incomplete ({copied} of {original} rows). Nothing was changed.")
            rows += copied
    return name, len(tables), rows


class Command(BaseCommand):
    help = "Vercel production build: back up the database, then apply waiting migrations."

    def handle(self, *args, **opts):
        if os.getenv("VERCEL_ENV") != "production":
            self.stdout.write("Not a production build: the database is left alone.")
            return
        executor = MigrationExecutor(connection)
        if not executor.migration_plan(executor.loader.graph.leaf_nodes()):
            self.stdout.write("Database is up to date.")
            return
        if connection.vendor == "postgresql" and executor.loader.applied_migrations:
            schema, tables, rows = backup_tables()
            self.stdout.write(self.style.SUCCESS(f"Backup made: schema {schema} ({tables} tables, {rows} rows)."))
        call_command("migrate_safely", stdout=self.stdout)
