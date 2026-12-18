"""
Use the data of your OLD project folder in this NEW folder (after unzipping a new version):
products, attributes, photos, customers, orders, settings — everything.

    python manage.py bring_old_data                       (finds the old folder by itself and asks first)
    python manage.py bring_old_data "C:\\Users\\you\\Music\\hdiamond-jewellery-old"
START-WINDOWS.bat / start-mac-linux.sh run it automatically (--auto) the first time a new folder is started.

What it does:
  1. Finds the old folder's db.sqlite3 (next to this folder, or the folder you give).
  2. Keeps a backup of this folder's current database (db.before-old-data-<time>.sqlite3), if there is one.
  3. Copies the old database here and the old uploaded photos (media) — existing photos here are never overwritten.
  4. Upgrades the copied database to this version (python manage.py migrate). Nothing is deleted.
The old folder is only read, never changed. If the upgrade fails, this folder's previous database is put back.
"""
import shutil
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connections
from django.utils import timezone


def database_in(folder):
    path = Path(folder) / "db.sqlite3"
    return path if path.is_file() and path.stat().st_size > 0 else None


class Command(BaseCommand):
    help = "Copy the database and photos of your old project folder into this folder, then upgrade them."

    def add_arguments(self, parser):
        parser.add_argument("old_folder", nargs="?", help="The old project folder (the one with db.sqlite3).")
        parser.add_argument("--yes", action="store_true", help="Don't ask before copying.")
        parser.add_argument("--auto", action="store_true",
                            help="Used by START-WINDOWS.bat: only when this folder has no database yet; "
                                 "does nothing if no old folder is found.")

    def find_old_folder(self, here):
        """Project folders next to this one (and one level up) that have a database, newest first."""
        found = []
        for parent in {here.parent, here.parent.parent}:
            try:
                children = list(parent.iterdir())
            except OSError:
                continue
            for folder in children:
                for candidate in (folder, folder / folder.name):  # “X\X” when a zip was unpacked into its own folder
                    try:
                        if candidate.resolve() != here and (candidate / "manage.py").is_file() and database_in(candidate):
                            found.append(candidate.resolve())
                    except OSError:
                        pass
        return sorted(set(found), key=lambda f: (f / "db.sqlite3").stat().st_mtime, reverse=True)

    def handle(self, old_folder=None, yes=False, auto=False, **options):
        db = settings.DATABASES["default"]
        if "sqlite" not in db["ENGINE"]:
            raise CommandError("This folder uses PostgreSQL (DATABASE_URL), so your data is not inside the project "
                               "folder and nothing needs copying — just run: python manage.py migrate")
        here = Path(settings.BASE_DIR).resolve()
        target = Path(db["NAME"]).resolve()

        if auto:
            if target.is_file() and target.stat().st_size:
                return  # this folder already has its own data
            candidates = self.find_old_folder(here)
            if not candidates:
                return
            self.stdout.write(f"This is a new folder. Your old website data was found in: {candidates[0]}")
            answer = "y" if yes else input("Bring your old products, attributes, photos, customers and orders here? [Y/n] ")
            if answer.strip().lower() not in ("", "y", "yes"):
                self.stdout.write("Starting with an empty website.")
                return
            old_folder, yes = str(candidates[0]), True
        if old_folder:
            old = Path(old_folder).expanduser().resolve()
            if old.is_file() and old.suffix == ".sqlite3":
                old = old.parent
        else:
            candidates = self.find_old_folder(here)
            if not candidates:
                raise CommandError("No old project folder with a db.sqlite3 was found next to this folder. Run it "
                                   'with the old folder, e.g.: python manage.py bring_old_data "C:\\path\\to\\old-folder"')
            old = candidates[0]
            if len(candidates) > 1:
                self.stdout.write("Old folders found (newest database first):")
                for c in candidates:
                    stamp = timezone.datetime.fromtimestamp((c / "db.sqlite3").stat().st_mtime)
                    self.stdout.write(f"  {c}   (database changed {stamp:%d %b %Y %H:%M})")
        old_db = database_in(old)
        if old_db is None:
            raise CommandError(f"There is no db.sqlite3 in {old}")
        if old_db.resolve() == target:
            raise CommandError("That is this folder's own database — give the OLD folder.")

        self.stdout.write(f"Old data from: {old}")
        if not yes and input("Copy its database and photos into this folder? [y/N] ").strip().lower() not in ("y", "yes"):
            self.stdout.write("Nothing changed.")
            return

        connections.close_all()
        backup = None
        if target.is_file() and target.stat().st_size:
            backup = target.with_name(f"db.before-old-data-{timezone.now():%Y%m%d-%H%M%S}.sqlite3")
            shutil.copy2(target, backup)
            self.stdout.write(f"Backup of this folder's database: {backup.name}")
        shutil.copy2(old_db, target)

        copied = 0
        old_media, new_media = old / "media", Path(settings.MEDIA_ROOT)
        if old_media.is_dir():
            for src in old_media.rglob("*"):
                dest = new_media / src.relative_to(old_media)
                if src.is_file() and not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dest)
                    copied += 1
        self.stdout.write(f"Database copied. Photos copied: {copied}.")

        try:
            call_command("migrate", interactive=False, stdout=self.stdout)
        except Exception as exc:
            connections.close_all()
            if backup:
                shutil.copy2(backup, target)
            else:
                target.unlink(missing_ok=True)
            raise CommandError(
                f"The old database could not be upgraded ({exc}). This folder's database was put back. If the old "
                f"database came from a different version, use instead: python manage.py import_old_database \"{old_db}\"")
        self.stdout.write(self.style.SUCCESS("Done — your old products, attributes, photos, customers and orders are "
                                             "here. Start the server: python manage.py runserver"))
