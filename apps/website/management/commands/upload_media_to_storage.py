"""
Copy your existing uploaded images (the local media/ folder) to the permanent media storage (S3 / R2 bucket),
keeping exactly the same file names, so every product, gallery, variation, review and homepage picture in
the database keeps working without changing a single image path.

    python manage.py upload_media_to_storage --dry-run          # show what would be copied
    python manage.py upload_media_to_storage                    # copy (files already in the bucket are skipped)
    python manage.py upload_media_to_storage --source D:\\old\\media
    python manage.py upload_media_to_storage --verify           # only check: are all pictures in the bucket?

Safe to run any number of times: it never deletes or replaces a file in the bucket, never changes the
database and never deletes anything from your local folder. Run it on your own computer with the same
DATABASE_URL and AWS_* values as the live site (see DEPLOYMENT_GUIDE.md, "Move your existing images").
"""
import mimetypes
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.files.storage import FileSystemStorage, default_storage
from django.core.management.base import BaseCommand, CommandError

from apps.website.media_files import referenced_media_names


class Command(BaseCommand):
    help = "Copy local media/ files to the configured media storage (same names), or verify they are there."

    def add_arguments(self, parser):
        parser.add_argument("--source", default=str(settings.MEDIA_ROOT), help="Local media folder to copy from.")
        parser.add_argument("--dry-run", action="store_true", help="List what would be copied; copy nothing.")
        parser.add_argument("--verify", action="store_true",
                            help="Only check that every picture the database uses exists in the storage.")
        parser.add_argument("--all-files", action="store_true",
                            help="Copy every file in the folder, not only the ones the database uses.")

    def handle(self, *args, source, dry_run=False, verify=False, all_files=False, **opts):
        referenced = referenced_media_names()
        if verify:
            return self.verify(referenced)
        if isinstance(default_storage, FileSystemStorage):
            raise CommandError("The media storage is the local folder (MEDIA_STORAGE=local). Set MEDIA_STORAGE=s3 and "
                               "the AWS_* variables first; then this command copies media/ into the bucket.")
        root = Path(source).resolve()
        if not root.is_dir():
            raise CommandError(f"Folder not found: {root}")

        if all_files:
            names = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
        else:
            names = referenced
        copied = skipped = missing = 0
        for name in names:
            path = (root / name).resolve()
            if root not in path.parents or not path.is_file():
                missing += 1
                self.stdout.write(self.style.WARNING(f"  not in local folder: {name}"))
                continue
            if default_storage.exists(name):
                skipped += 1
                continue
            if dry_run:
                self.stdout.write(f"  would copy: {name}")
                copied += 1
                continue
            with path.open("rb") as fh:
                saved = default_storage.save(name, File(fh, name=path.name))
            if saved != name:  # cannot happen after exists() above, but never leave a broken reference silently
                raise CommandError(f"Storage saved {name} as {saved}; stopping so nothing is mismatched.")
            copied += 1
            self.stdout.write(f"  copied: {name} ({mimetypes.guess_type(name)[0] or 'file'})")

        verb = "Would copy" if dry_run else "Copied"
        self.stdout.write(self.style.SUCCESS(
            f"{verb} {copied} file(s); {skipped} already in storage; {missing} not found locally."))
        if missing:
            self.stdout.write("Files 'not in local folder' are used by the database but missing from your media folder "
                              "(they were already missing before). Re-upload those pictures in the dashboard.")

    def verify(self, referenced):
        absent = [name for name in referenced if not default_storage.exists(name)]
        for name in absent:
            self.stdout.write(self.style.WARNING(f"  missing: {name}"))
        if absent:
            raise CommandError(f"{len(absent)} of {len(referenced)} picture(s) used by the database are missing from "
                               "the media storage. Run: python manage.py upload_media_to_storage")
        self.stdout.write(self.style.SUCCESS(f"All {len(referenced)} picture(s) used by the database are in storage."))
