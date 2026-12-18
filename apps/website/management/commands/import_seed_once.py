"""
Load your old data into the LIVE database once, automatically, during the first deploy.

    python manage.py import_seed_once                 # what Render runs (pre-deploy, after migrate_safely)
    python manage.py import_seed_once --file data.json   # same, from a local file (rehearsals / tests)
    python manage.py import_seed_once --upload data.json # from your computer: put the export in the private bucket
    python manage.py import_seed_once --delete-seed      # from your computer, AFTER a successful import: remove it

Where the data comes from
  The `data.json` made by `python manage.py backup_data`, uploaded to the PRIVATE bucket at SEED_DATA_KEY
  (default `private/seed/data.json`). That is outside the public media folder (AWS_LOCATION, default `media/`),
  so the site never links to it. `.json.gz` is accepted too.

When it imports
  Only when the live database has no real data: no user accounts, no products and no orders. Otherwise it prints
  what it found and does nothing (it does not even read the bucket). So after the first successful import every
  later deploy is a no-op, and you can delete the seed file from the bucket.

How it stays safe
  - One database transaction: either everything is imported, or nothing is (the database stays as it was).
  - A PostgreSQL advisory lock plus a re-check of "no real data" inside the lock: two instances can never import
    at the same time, and a second run never imports again.
  - Rows that migrations already created (homepage sections, attributes, settings...) are matched by their
    unique values (or by section kind / singleton id) and updated in place instead of duplicated. References in
    the export are re-pointed to them, so there are no duplicates and no id conflicts. Nothing is deleted:
    rows that only the new version has are kept and listed.
  - After the import it checks that every exported row is in the database, resets the PostgreSQL id sequences
    (so new orders/products get fresh ids) and, with a bucket, checks that every photo the data uses exists.
  - Any problem stops with a clear message and a non-zero exit code: Render then stops the deploy and the
    database is unchanged.

Settings (environment variables)
  SEED_IMPORT=off                 never import (default: on)
  SEED_DATA_KEY                   bucket key of the export (default private/seed/data.json)
  SEED_ALLOW_MISSING_MEDIA=True   import even if some photos used by the data are missing from the bucket
"""
import gzip
import json
import os
from collections import defaultdict
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import serializers
from django.core.files.storage import FileSystemStorage, default_storage
from django.core.management.base import BaseCommand, CommandError
from django.core.management.color import no_style
from django.db import DEFAULT_DB_ALIAS, connections, models, transaction

LOCK_ID = 0x4844_5345  # "HDSE": different from migrate_safely's lock
DEFAULT_KEY = "private/seed/data.json"

# Rows that have no unique column but are logically one-per-kind (created by migrations).
LOGICAL_KEYS = {
    "website.HomeSection": lambda obj: ("kind", obj.kind) if obj.kind in type(obj).BUILT_IN else None,
}


def env_bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def has_real_data():
    from apps.orders.models import Order
    from apps.products.models import Product
    User = get_user_model()
    found = {"users": User.objects.count(), "products": Product.objects.count(), "orders": Order.objects.count()}
    return any(found.values()), found


def is_singleton(model):
    from apps.website.models import SingletonModel
    return issubclass(model, SingletonModel)


def unique_keys(model):
    """Lists of field attnames whose combined values identify one row (excluding the primary key)."""
    keys = []
    for f in model._meta.concrete_fields:
        if f.unique and not f.primary_key:
            keys.append([f.attname])
    for group in model._meta.unique_together:
        keys.append([model._meta.get_field(n).attname for n in group])
    for c in model._meta.constraints:
        if isinstance(c, models.UniqueConstraint) and c.fields and c.condition is None and not c.expressions:
            keys.append([model._meta.get_field(n).attname for n in c.fields])
    return keys


class Command(BaseCommand):
    help = "Import the data export from the private bucket once, if the live database has no real data yet."

    def add_arguments(self, parser):
        parser.add_argument("--file", help="Read the export from this local file instead of the bucket.")
        parser.add_argument("--upload", metavar="DATA_JSON",
                            help="Upload this export to the private bucket location (never replaces an existing file).")
        parser.add_argument("--delete-seed", action="store_true",
                            help="Delete the export from the bucket. Only allowed when DATABASE_URL points at a "
                                 "database that already has the imported data.")

    # ------------------------------------------------------------------ entry
    def handle(self, *args, file=None, upload=None, delete_seed=False, **opts):
        if upload:
            return self.upload(upload)
        if delete_seed:
            return self.delete_seed()
        if os.getenv("SEED_IMPORT", "on").strip().lower() in {"off", "0", "false", "no"}:
            self.stdout.write("SEED_IMPORT=off: seed import skipped.")
            return
        connection = connections[DEFAULT_DB_ALIAS]
        try:
            connection.ensure_connection()
        except Exception as exc:  # noqa: BLE001
            raise CommandError(f"Cannot connect to the database ({exc}). Nothing was changed.") from exc

        # Quick check outside the lock: the normal case after the first deploy.
        real, found = has_real_data()
        if real:
            self.stdout.write(self.style.SUCCESS(
                f"Live database already has data ({self.describe(found)}). Seed import not needed; nothing changed."))
            return

        try:
            with transaction.atomic():
                if connection.vendor == "postgresql":
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [LOCK_ID])  # released at commit/rollback
                real, found = has_real_data()  # re-check: another instance may have imported meanwhile
                if real:
                    self.stdout.write(self.style.SUCCESS(
                        f"Another instance has already imported the data ({self.describe(found)}). Nothing changed."))
                    return
                raw, source = self.read_seed(file)
                self.import_seed(connection, raw, source)
        except CommandError:
            raise
        except Exception as exc:  # noqa: BLE001 - any error: transaction rolled back, deploy stopped
            raise CommandError(f"Seed import FAILED and was rolled back; the database is unchanged.\n"
                               f"{type(exc).__name__}: {exc}") from exc

    # ------------------------------------------------------------------ bucket helpers
    @staticmethod
    def seed_key():
        key = os.getenv("SEED_DATA_KEY", DEFAULT_KEY).strip().lstrip("/")
        if isinstance(default_storage, FileSystemStorage):
            raise CommandError(
                "MEDIA_STORAGE is not s3, so the seed file cannot be read from or written to the bucket. Set "
                "MEDIA_STORAGE=s3 and the AWS_* variables (or set SEED_IMPORT=off to start with an empty site).")
        media_prefix = (getattr(settings, "AWS_LOCATION", "") or "").strip("/")
        if media_prefix and (key == media_prefix or key.startswith(media_prefix + "/")):
            raise CommandError(f"SEED_DATA_KEY={key} is inside the public media folder '{media_prefix}/'. "
                               f"Put the export outside it, e.g. {DEFAULT_KEY}.")
        return key

    @staticmethod
    def bucket(key):
        from storages.backends.s3 import S3Storage
        return S3Storage(location="", file_overwrite=False)

    def upload(self, path):
        key = self.seed_key()
        path = Path(path).expanduser()
        if not path.is_file():
            raise CommandError(f"File not found: {path}")
        raw = path.read_bytes()
        self.check_export(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw, str(path))
        bucket = self.bucket(key)
        if bucket.exists(key):
            raise CommandError(f"There is already a seed file at {settings.AWS_STORAGE_BUCKET_NAME}/{key}. It was not "
                               "replaced. Delete it in the Cloudflare dashboard first if you really want a new one.")
        from django.core.files.base import ContentFile
        saved = bucket.save(key, ContentFile(raw))
        if saved != key or not bucket.exists(key):
            raise CommandError(f"Upload problem: saved as {saved}, expected {key}.")
        self.stdout.write(self.style.SUCCESS(f"Uploaded {path.name} ({len(raw):,} bytes) to the PRIVATE location "
                                             f"{settings.AWS_STORAGE_BUCKET_NAME}/{key}."))

    def delete_seed(self):
        key = self.seed_key()
        real, found = has_real_data()
        if not real:
            raise CommandError("This database has no imported data yet, so the seed file was NOT deleted. Run this "
                               "with DATABASE_URL set to the LIVE database (Render: External Database URL).")
        bucket = self.bucket(key)
        if not bucket.exists(key):
            self.stdout.write(f"No seed file at {settings.AWS_STORAGE_BUCKET_NAME}/{key}; nothing to delete.")
            return
        bucket.delete(key)
        self.stdout.write(self.style.SUCCESS(f"Live database has {self.describe(found)}. Seed file "
                                             f"{settings.AWS_STORAGE_BUCKET_NAME}/{key} deleted."))

    @staticmethod
    def describe(found):
        return ", ".join(f"{n} {k}" for k, n in found.items())

    # ------------------------------------------------------------------ reading
    def read_seed(self, file):
        if file:
            path = Path(file).expanduser()
            if not path.is_file():
                raise CommandError(f"Seed file not found: {path}. Nothing was changed.")
            data, source = path.read_bytes(), str(path)
        else:
            key = self.seed_key()
            bucket = self.bucket(key)
            if not bucket.exists(key):
                raise CommandError(
                    f"The live database is empty and the seed file was not found in bucket "
                    f"'{settings.AWS_STORAGE_BUCKET_NAME}' at '{key}'. Upload data.json there (DEPLOYMENT_GUIDE "
                    "section 5), or set SEED_IMPORT=off to start with an empty site. Nothing was changed.")
            with bucket.open(key, "rb") as fh:
                data = fh.read()
            source = f"bucket {settings.AWS_STORAGE_BUCKET_NAME}/{key}"
        if data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        return self.check_export(data, source), source

    @staticmethod
    def check_export(data, source):
        try:
            text = data.decode("utf-8")
            parsed = json.loads(text)
        except (UnicodeDecodeError, ValueError) as exc:
            raise CommandError(f"The seed file ({source}) is not a valid data.json export: {exc}") from exc
        labels = {str(o.get("model", "")).lower() for o in parsed if isinstance(o, dict)} if isinstance(parsed, list) else set()
        if not {"auth.user", "products.product"} <= labels:
            raise CommandError(f"The seed file ({source}) does not look like an H Diamond export from backup_data "
                               "(no users or products in it). Nothing was changed.")
        return text

    # ------------------------------------------------------------------ import
    def import_seed(self, connection, text, source):
        self.stdout.write(f"Live database is empty. Importing seed from {source} ...")
        raw = json.loads(text)
        # Highest id in the export per model, so rows that must move get ids that clash with nothing.
        max_seed_pk = defaultdict(int)
        for o in raw:
            if isinstance(o.get("pk"), int):
                max_seed_pk[o["model"].lower()] = max(max_seed_pk[o["model"].lower()], o["pk"])

        seed_models = {apps.get_model(o["model"]) for o in raw}
        preexisting = {m: {obj.pk: obj for obj in m._base_manager.all()} for m in seed_models}
        claimed = defaultdict(set)          # pre-existing pks matched to a seed row
        next_pk = {}                        # model -> next free id for moved rows
        pkmap = defaultdict(dict)           # model -> {seed pk: live pk} (only where they differ)
        m2m_pending = []                    # (model, live pk, {field: [seed pks]})
        expected = defaultdict(list)        # model -> live pks (or natural keys) that must exist afterwards
        updated, moved = defaultdict(int), defaultdict(int)

        for d in serializers.deserialize("json", text, handle_forward_references=True):
            obj = d.object
            model = type(obj)
            seed_pk = obj.pk
            # Re-point foreign keys to rows that got a different id.
            for f in model._meta.concrete_fields:
                if f.is_relation and (f.many_to_one or f.one_to_one):
                    val = getattr(obj, f.attname)
                    target = f.related_model._meta.concrete_model
                    if val is not None and val in pkmap[target]:
                        setattr(obj, f.attname, pkmap[target][val])
            match = self.find_match(model, obj, preexisting[model], claimed[model])
            if match is not None:
                obj.pk = match.pk
                claimed[model].add(match.pk)
                updated[model._meta.label] += 1
            elif seed_pk is not None and seed_pk in preexisting[model]:
                # Id taken by a row a migration created: give this row a fresh id and remember it.
                if model not in next_pk:
                    next_pk[model] = max([seed_pk, max_seed_pk[model._meta.label_lower], *preexisting[model]]) + 1
                obj.pk = next_pk[model]
                next_pk[model] += 1
                moved[model._meta.label] += 1
            if seed_pk is not None and obj.pk != seed_pk:
                pkmap[model][seed_pk] = obj.pk
            # raw save: no custom save() logic, signals see raw=True (same as loaddata)
            models.Model.save_base(obj, raw=True, using=connection.alias)
            if d.deferred_fields:
                d.save_deferred_fields(using=connection.alias)
            if d.m2m_data:
                m2m_pending.append((model, obj.pk, d.m2m_data))
            expected[model].append(obj.pk)

        for model, pk, m2m in m2m_pending:
            instance = model._base_manager.get(pk=pk)
            for name, values in m2m.items():
                rel = model._meta.get_field(name).related_model._meta.concrete_model
                getattr(instance, name).add(*[pkmap[rel].get(v, v) for v in values])

        connection.check_constraints()
        self.verify(expected)
        self.reset_sequences(connection, seed_models)
        self.check_media()

        total = sum(len(v) for v in expected.values())
        self.stdout.write(self.style.SUCCESS(f"Imported {total} rows from the seed."))
        for label, n in sorted(updated.items()):
            self.stdout.write(f"  {label}: {n} row(s) created by migrations were updated with your data (no duplicates)")
        for label, n in sorted(moved.items()):
            self.stdout.write(f"  {label}: {n} row(s) got a new id because a migration had used theirs")
        extra = []
        for model, rows in preexisting.items():
            left = sorted(set(rows) - claimed[model])
            if left:
                extra.append(f"{model._meta.label} ({len(left)}: ids {', '.join(map(str, left[:10]))})")
        if extra:
            self.stdout.write(self.style.WARNING(
                "  Rows created by this version's migrations that were not in your export (kept): " + "; ".join(extra)))
        _, found = has_real_data()
        self.stdout.write(self.style.SUCCESS(f"Live database now has {self.describe(found)}. "
                                             "You can now delete the seed file from the bucket."))

    def find_match(self, model, obj, existing, claimed):
        if not existing:
            return None
        candidates = []
        if is_singleton(model):
            candidates.append(existing.get(1) if 1 not in claimed else None)
        logical = LOGICAL_KEYS.get(model._meta.label)
        if logical:
            key = logical(obj)
            if key:
                candidates += [r for pk, r in existing.items() if pk not in claimed and getattr(r, key[0]) == key[1]][:1]
        for attnames in unique_keys(model):
            values = [getattr(obj, a) for a in attnames]
            if any(v is None or v == "" for v in values):
                continue
            candidates += [r for pk, r in existing.items()
                           if pk not in claimed and [getattr(r, a) for a in attnames] == values]
        candidates = {c.pk: c for c in candidates if c is not None}
        if len(candidates) > 1:
            raise CommandError(f"{model._meta.label}: one row of the export matches {len(candidates)} different rows "
                               f"already in the database (ids {sorted(candidates)}). Nothing was changed.")
        return next(iter(candidates.values()), None)

    def verify(self, expected):
        problems = []
        for model, pks in expected.items():
            present = model._base_manager.filter(pk__in=pks).count()
            if present != len(set(pks)):
                problems.append(f"{model._meta.label}: {present} of {len(set(pks))} rows present")
        if problems:
            raise CommandError("Verification after import failed: " + "; ".join(problems))

    def reset_sequences(self, connection, seed_models):
        if connection.vendor != "postgresql":
            return
        # Statements only (no BEGIN/COMMIT, unlike `manage.py sqlsequencereset`), so they stay inside this
        # transaction and are undone together with everything else if a later check fails.
        labels = {m._meta.app_label for m in seed_models} | {"auth"}
        all_models = [m for label in labels for m in apps.get_app_config(label).get_models(include_auto_created=True)]
        statements = connection.ops.sequence_reset_sql(no_style(), all_models)
        with connection.cursor() as cursor:
            for sql in statements:
                cursor.execute(sql)
        self.stdout.write(f"  PostgreSQL id sequences reset ({len(statements)} tables).")

    def check_media(self):
        if isinstance(default_storage, FileSystemStorage):
            return
        from apps.website.media_files import referenced_media_names
        names = referenced_media_names()
        missing = [n for n in names if not default_storage.exists(n)]
        if not missing:
            self.stdout.write(f"  All {len(names)} photo(s) used by the data are in the bucket.")
            return
        listing = "\n    ".join(missing[:30]) + ("\n    ..." if len(missing) > 30 else "")
        if env_bool("SEED_ALLOW_MISSING_MEDIA"):
            self.stdout.write(self.style.WARNING(f"  {len(missing)} photo(s) missing from the bucket "
                                                 f"(SEED_ALLOW_MISSING_MEDIA=True):\n    {listing}"))
            return
        raise CommandError(f"{len(missing)} of {len(names)} photo(s) used by the data are missing from the bucket:\n"
                           f"    {listing}\nRun upload_media_to_storage first (or set SEED_ALLOW_MISSING_MEDIA=True). "
                           "Nothing was imported.")
