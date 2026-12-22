"""
Back up the database and the uploaded media files.

    python manage.py backup_data                 # -> backups/<timestamp>/
    python manage.py backup_data --no-media
    python manage.py backup_data --output D:\\my-backups

What is saved:
  - db.sqlite3  an exact copy of the SQLite database (when SQLite is used) — a complete backup on its own
  - data.json   all data as JSON (works for SQLite and PostgreSQL; used to move between databases)
  - media.zip   the uploaded images

It also works BEFORE `migrate` when upgrading to a new version: the database copy is made first,
and the JSON export (which needs the upgraded tables) is skipped with a clear message.

Restore:
  SQLite:  stop the site, then put the backed-up db.sqlite3 back in place of the project's db.sqlite3
  Any DB:  python manage.py migrate
           python manage.py loaddata backups/<timestamp>/data.json
  Images:  unzip media.zip into the media/ folder
           (bucket: unzip it, then  python manage.py upload_media_to_storage --source <unzipped folder>)
"""
import shutil
import sqlite3
import zipfile
from pathlib import Path

from django.conf import settings
from django.core.files.storage import FileSystemStorage, default_storage
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, connections
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from apps.website.media_files import referenced_media_names


def pending_migrations(connection):
    """Migrations not yet applied to this database (e.g. just after copying in a new version)."""
    executor = MigrationExecutor(connection)
    return executor.migration_plan(executor.loader.graph.leaf_nodes())


class Command(BaseCommand):
    help = "Back up the database (exact SQLite copy + JSON) and uploaded images (zip)."

    def add_arguments(self, parser):
        parser.add_argument("--output", default=str(Path(settings.BASE_DIR) / "backups"))
        parser.add_argument("--no-media", action="store_true")

    def handle(self, *args, output, no_media=False, **opts):
        connection = connections[DEFAULT_DB_ALIAS]
        folder = Path(output) / timezone.localtime().strftime("%Y-%m-%d_%H%M%S")
        folder.mkdir(parents=True, exist_ok=True)
        is_sqlite = connection.vendor == "sqlite"
        saved_something = False

        # 1) Exact copy of the SQLite database first — the most complete backup, works before or after migrate.
        if is_sqlite:
            target = folder / "db.sqlite3"
            connection.ensure_connection()
            dest = sqlite3.connect(target)
            try:
                connection.connection.backup(dest)  # SQLite's online backup: consistent even while the site runs
            finally:
                dest.close()
            saved_something = True
            self.stdout.write(self.style.SUCCESS(f"Database copied to {target}"))

        # 2) JSON export — needs the database to match this version of the code.
        pending = pending_migrations(connection)
        if pending:
            names = ", ".join(f"{m.app_label}.{m.name}" for m, _ in pending[:5]) + (" …" if len(pending) > 5 else "")
            self.stdout.write(self.style.WARNING(
                f"\nThis database has not been upgraded to this version yet ({len(pending)} update(s) waiting: {names}).\n"
                "The JSON export was skipped because it needs the upgraded tables."))
            if is_sqlite:
                self.stdout.write("The database copy above is a complete backup. Next, upgrade the database with:\n"
                                  "    python manage.py migrate")
            else:
                self.stdout.write(self.style.ERROR(
                    "With PostgreSQL, back up with pg_dump before running migrate, e.g.:\n"
                    "    pg_dump -Fc -U <user> -h <host> <database> > before-upgrade.pgdump"))
        else:
            data_file = folder / "data.json"
            try:
                with data_file.open("w", encoding="utf-8") as fh:
                    call_command("dumpdata", natural_foreign=True, natural_primary=True, indent=1,
                                 exclude=["contenttypes", "auth.permission", "sessions", "admin.logentry",
                                          "customers.loginthrottle"], stdout=fh)
            except CommandError as exc:
                data_file.unlink(missing_ok=True)
                if not saved_something:
                    raise
                self.stdout.write(self.style.WARNING(f"JSON export failed ({exc}). The database copy above is still complete."))
            else:
                saved_something = True
                self.stdout.write(self.style.SUCCESS(f"Data saved as JSON to {data_file}"))

        # 3) Uploaded images
        if not no_media:
            if isinstance(default_storage, FileSystemStorage):
                media = Path(settings.MEDIA_ROOT)
                if media.exists() and any(media.iterdir()):
                    archive = shutil.make_archive(str(folder / "media"), "zip", root_dir=media)
                    self.stdout.write(self.style.SUCCESS(f"Uploaded images saved to {archive}"))
            else:
                self.backup_remote_media(folder / "media.zip")

        if not saved_something:
            raise CommandError("No database backup could be made — see the messages above. Nothing was changed.")
        self.stdout.write(f"\nBackup folder: {folder}\n"
                          "Keep backups somewhere safe (they contain customer data). Never put them in a public folder.")

    def backup_remote_media(self, archive):
        """Media in a bucket (MEDIA_STORAGE=s3): download every picture the database uses into media.zip,
        with the same folder structure as a local media/ folder (so it can be restored either way)."""
        names, missing = referenced_media_names(), []
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            for name in names:
                if not default_storage.exists(name):
                    missing.append(name)
                    continue
                with default_storage.open(name, "rb") as fh:
                    zf.writestr(name, fh.read())
        self.stdout.write(self.style.SUCCESS(
            f"{len(names) - len(missing)} uploaded image(s) downloaded from the media storage to {archive}"))
        for name in missing:
            self.stdout.write(self.style.WARNING(f"  not found in storage: {name}"))
