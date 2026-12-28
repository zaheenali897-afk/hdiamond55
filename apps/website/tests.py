"""Deployment / production-readiness tests: health checks, database outages, safe migrations, media storage
commands, the homepage card button and the production settings for Vercel, Render and Railway."""
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import InMemoryStorage
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError
from django.test import TestCase, override_settings

from apps.products.models import Category, Product, ProductVariation
from apps.products.tests.helpers import MediaTestMixin, make_image

BASE_DIR = Path(settings.BASE_DIR)


class HealthEndpointTests(TestCase):
    @override_settings(ALLOWED_HOSTS=["example.com"], SECURE_SSL_REDIRECT=True)
    def test_liveness_works_on_internal_host_over_http(self):
        # Platforms call the health check on an internal address over plain HTTP.
        response = self.client.get("/healthz/", HTTP_HOST="healthcheck.railway.app")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertEqual(response["Cache-Control"], "no-store")

    @override_settings(ALLOWED_HOSTS=["example.com"], SECURE_SSL_REDIRECT=True)
    def test_readiness_checks_database(self):
        response = self.client.get("/readyz/", HTTP_HOST="10.0.0.5")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["database"], "ok")

    def test_readiness_reports_database_outage_without_details(self):
        with mock.patch("apps.website.health.connections") as conns, self.assertLogs("apps.health", "ERROR"):
            conns.__getitem__.return_value.cursor.side_effect = OperationalError("password authentication failed")
            response = self.client.get("/readyz")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "error", "database": "unavailable"})
        self.assertNotIn(b"password", response.content)

    @override_settings(ALLOWED_HOSTS=["example.com"])
    def test_other_pages_still_check_the_host(self):
        self.assertEqual(self.client.get("/", HTTP_HOST="evil.example").status_code, 400)


class DatabaseOutageTests(TestCase):
    def test_database_outage_shows_friendly_503_and_is_logged(self):
        with mock.patch("apps.website.views.HomeView.get", side_effect=OperationalError("could not connect")), \
                self.assertLogs("apps.health", "ERROR") as logs:
            response = self.client.get("/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response["Retry-After"], "30")
        self.assertIn(b"back in a moment", response.content)
        self.assertNotIn(b"could not connect", response.content)
        self.assertIn("Database unavailable", logs.output[0])

    def test_other_errors_are_not_hidden(self):
        with mock.patch("apps.website.views.HomeView.get", side_effect=ValueError("bug")):
            with self.assertRaises(ValueError):
                self.client.get("/")


class UploadLimitScriptTests(TestCase):
    @override_settings(UPLOAD_REQUEST_LIMIT=0)
    def test_not_loaded_without_a_limit(self):
        self.assertNotIn("upload-limit.js", self.client.get("/").content.decode())

    @override_settings(UPLOAD_REQUEST_LIMIT=4_400_000)
    def test_loaded_with_the_vercel_limit(self):
        html = self.client.get("/").content.decode()
        self.assertIn("upload-limit.js", html)
        self.assertIn('data-limit="4400000"', html)


class MigrateSafelyTests(TestCase):
    def test_up_to_date_database(self):
        out = io.StringIO()
        call_command("migrate_safely", stdout=out)
        self.assertIn("up to date", out.getvalue())


class HomepageCardButtonTests(TestCase):
    def test_choose_options_button_is_gone_and_quick_add_stays(self):
        from apps.website.models import HomeProductCard
        cat = Category.objects.create(name="Rings")
        needs_choice = Product.objects.create(name="Sized", sku="S1", category=cat, regular_price=100,
                                              made_to_order=True, product_type=Product.ProductType.VARIABLE)
        # Without a variation customers can't open the product, so the homepage doesn't show it either.
        ProductVariation.objects.create(product=needs_choice, sku="S1-A", regular_price=100, availability="made_to_order")
        simple = Product.objects.create(name="Simple", sku="S2", category=cat, regular_price=100, made_to_order=True)
        HomeProductCard.objects.create(section="favourites", product=needs_choice, sort_order=0)
        HomeProductCard.objects.create(section="favourites", product=simple, sort_order=1)
        html = self.client.get("/").content.decode()
        self.assertNotIn("Choose options", html)
        self.assertIn("Quick add", html)
        # The card still opens the product page.
        self.assertIn('data-href="%s"' % needs_choice.get_absolute_url(), html)


class MediaStorageCommandTests(MediaTestMixin, TestCase):
    def setUp(self):
        self.cat = Category.objects.create(name="Rings")
        self.product = Product.objects.create(name="Ring", sku="R1", category=self.cat, regular_price=10)
        self.product.main_image.save("ring photo (1).jpg", make_image(), save=True)
        self.name = self.product.main_image.name
        self.bucket = InMemoryStorage()

    def run_cmd(self, *args):
        out = io.StringIO()
        with mock.patch("apps.website.management.commands.upload_media_to_storage.default_storage", self.bucket):
            call_command("upload_media_to_storage", *args, stdout=out)
        return out.getvalue()

    def test_copies_with_identical_names_and_never_overwrites(self):
        self.assertIn("would copy", self.run_cmd("--dry-run"))
        self.assertFalse(self.bucket.exists(self.name))
        self.run_cmd()
        self.assertTrue(self.bucket.exists(self.name))  # same name: the database reference keeps working
        original = self.bucket.open(self.name).read()
        self.bucket.delete(self.name)
        self.bucket.save(self.name, ContentFile(b"edited in bucket"))
        out = self.run_cmd()
        self.assertIn("1 already in storage", out)
        self.assertEqual(self.bucket.open(self.name).read(), b"edited in bucket")
        self.assertNotEqual(original, b"edited in bucket")

    def test_verify_reports_missing_files(self):
        with self.assertRaises(CommandError):
            self.run_cmd("--verify")
        self.run_cmd()
        self.assertIn("All 1 picture", self.run_cmd("--verify"))

    def test_refuses_to_run_against_local_storage(self):
        with self.assertRaises(CommandError):
            call_command("upload_media_to_storage", stdout=io.StringIO())

    def test_backup_downloads_bucket_media(self):
        import zipfile

        from apps.website.management.commands.backup_data import Command as Backup
        self.run_cmd()
        archive = Path(tempfile.mkdtemp()) / "media.zip"
        with mock.patch("apps.website.management.commands.backup_data.default_storage", self.bucket):
            Backup(stdout=io.StringIO()).backup_remote_media(archive)
        self.assertIn(self.name, zipfile.ZipFile(archive).namelist())


def load_settings(**env):
    """Import config.settings in a clean interpreter with exactly these environment variables."""
    base = {k: v for k, v in os.environ.items() if k in {"PATH", "HOME", "LANG", "SYSTEMROOT"}}
    base.update({"DJANGO_SETTINGS_MODULE": "config.settings", "PYTHONDONTWRITEBYTECODE": "1"})
    base.update(env)
    code = ("import json, django; from django.conf import settings as s; django.setup();"
            "print(json.dumps({'DEBUG': s.DEBUG, 'DB': s.DATABASES['default'], 'HOSTS': s.ALLOWED_HOSTS,"
            "'CSRF': s.CSRF_TRUSTED_ORIGINS, 'STORAGES': s.STORAGES, 'HSTS': getattr(s, 'SECURE_HSTS_SECONDS', 0),"
            "'UPLOAD': s.UPLOAD_REQUEST_LIMIT, 'MW': s.MIDDLEWARE}, default=str))")
    with tempfile.TemporaryDirectory() as cwd:
        return subprocess.run([sys.executable, "-c", code], cwd=cwd, env={**base, "PYTHONPATH": str(BASE_DIR)},
                              capture_output=True, text=True, timeout=60)


KEY = "k" * 50
S3 = {"AWS_STORAGE_BUCKET_NAME": "b", "AWS_ACCESS_KEY_ID": "id", "AWS_SECRET_ACCESS_KEY": "secret",
      "AWS_S3_ENDPOINT_URL": "https://acc.r2.cloudflarestorage.com", "AWS_S3_REGION_NAME": "auto"}
PG = {"DATABASE_URL": "postgresql://u:p%40ss@db.example.com:5432/hd?sslmode=require"}


class ProductionSettingsTests(TestCase):
    def settings_for(self, **env):
        if (BASE_DIR / ".env").exists():
            self.skipTest("a local .env would be read; these checks run on a clean checkout")
        return load_settings(**env)

    def ok(self, **env):
        result = self.settings_for(**env)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        return json.loads(result.stdout.strip().splitlines()[-1])

    def fails(self, message, **env):
        result = self.settings_for(**env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)

    def test_local_development_defaults_to_sqlite_and_local_media(self):
        s = self.ok(DJANGO_DEBUG="True")
        self.assertEqual(s["DB"]["ENGINE"], "django.db.backends.sqlite3")
        self.assertEqual(s["STORAGES"]["default"]["BACKEND"], "django.core.files.storage.FileSystemStorage")

    def test_secret_key_required_and_placeholder_refused(self):
        self.fails("DJANGO_SECRET_KEY must be set", DJANGO_DEBUG="False")
        self.fails("placeholder", DJANGO_DEBUG="False", DJANGO_SECRET_KEY="replace-with-a-long-random-string")

    def test_render_production(self):
        s = self.ok(RENDER="true", RENDER_EXTERNAL_HOSTNAME="hdiamond.onrender.com", DJANGO_DEBUG="True",
                    DJANGO_SECRET_KEY=KEY, DJANGO_ALLOWED_HOSTS="hdiamondjewellery.co.uk", **PG, **S3)
        self.assertFalse(s["DEBUG"])  # forced off on a platform
        self.assertEqual(s["DB"]["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(s["DB"]["PASSWORD"], "p@ss")
        self.assertEqual(s["DB"]["OPTIONS"]["sslmode"], "require")
        self.assertEqual(s["DB"]["CONN_MAX_AGE"], 60)
        self.assertIn("hdiamond.onrender.com", s["HOSTS"])
        self.assertIn("https://hdiamondjewellery.co.uk", s["CSRF"])
        self.assertEqual(s["STORAGES"]["default"]["BACKEND"], "storages.backends.s3.S3Storage")
        self.assertEqual(s["HSTS"], 31536000)
        self.assertNotIn("apps.website.middleware.OriginalImagesMiddleware", s["MW"])

    def test_railway_production(self):
        s = self.ok(RAILWAY_ENVIRONMENT_NAME="production", RAILWAY_PUBLIC_DOMAIN="hd.up.railway.app",
                    DJANGO_SECRET_KEY=KEY, **PG, **S3)
        self.assertIn("hd.up.railway.app", s["HOSTS"])
        self.assertIn("https://hd.up.railway.app", s["CSRF"])

    def test_vercel_production(self):
        s = self.ok(VERCEL="1", VERCEL_URL="hd-abc.vercel.app", DJANGO_SECRET_KEY=KEY,
                    DATABASE_URL="postgres://u:p@ep-x-pooler.eu-west-2.aws.neon.tech/hd", **S3)
        self.assertEqual(s["DB"]["CONN_MAX_AGE"], 0)
        self.assertEqual(s["DB"]["OPTIONS"]["sslmode"], "require")
        self.assertEqual(s["STORAGES"]["staticfiles"]["BACKEND"],
                         "django.contrib.staticfiles.storage.StaticFilesStorage")
        self.assertEqual(s["UPLOAD"], 4_400_000)
        for host in ("hdiamond55.vercel.app", "hd-abc.vercel.app"):
            self.assertIn(host, s["HOSTS"])
            self.assertIn(f"https://{host}", s["CSRF"])
        self.assertFalse([x for x in s["HOSTS"] + s["CSRF"] if "*" in x or x.startswith(".")])  # nobody else's website

    def test_platforms_refuse_sqlite(self):
        for env in ({"RENDER": "true"}, {"RAILWAY_ENVIRONMENT_NAME": "production"}, {"VERCEL": "1"}):
            self.fails("SQLite cannot be used", DJANGO_SECRET_KEY=KEY, **env, **S3)

    def test_platforms_refuse_temporary_media(self):
        self.fails("Vercel cannot keep uploaded images", VERCEL="1", DJANGO_SECRET_KEY=KEY, **PG)
        self.fails("would be deleted", RENDER="true", DJANGO_SECRET_KEY=KEY, **PG)
        s = self.ok(RAILWAY_ENVIRONMENT_NAME="production", DJANGO_SECRET_KEY=KEY, ALLOW_LOCAL_MEDIA="True",
                    MEDIA_ROOT="/data/media", SERVE_MEDIA="True", **PG)
        self.assertEqual(s["STORAGES"]["default"]["BACKEND"], "django.core.files.storage.FileSystemStorage")

    def test_s3_needs_credentials(self):
        self.fails("needs AWS_ACCESS_KEY_ID", DJANGO_SECRET_KEY=KEY, MEDIA_STORAGE="s3", AWS_STORAGE_BUCKET_NAME="b")

    def test_non_postgres_database_url_refused(self):
        self.fails("must start with postgres", DJANGO_SECRET_KEY=KEY, DATABASE_URL="mysql://u:p@h/db")
