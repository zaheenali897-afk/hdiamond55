"""import_seed_once: one-time import of the data export during the first deploy."""
import io
import json
import os
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TestCase

from apps.orders.models import Order
from apps.products.models import Attribute, AttributeValue, Product
from apps.products.tests.helpers import make_catalogue
from apps.website.models import HomeSection

User = get_user_model()
TS = {"created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z"}
EXCLUDE = ["contenttypes", "auth.permission", "sessions", "admin.logentry"]


def dump():
    out = io.StringIO()
    call_command("dumpdata", natural_foreign=True, natural_primary=True, exclude=EXCLUDE, stdout=out)
    return out.getvalue()


class SeedTestBase(TestCase):
    def write(self, text):
        fh = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        fh.write(text if isinstance(text, str) else json.dumps(text))
        fh.close()
        self.addCleanup(os.unlink, fh.name)
        return fh.name

    def run_import(self, path):
        out = io.StringIO()
        call_command("import_seed_once", file=path, stdout=out)
        return out.getvalue()

    def wipe_business_data(self):
        """Back to what a freshly migrated database holds (test database only)."""
        Order.objects.all().delete()
        Product.objects.all().delete()
        User.objects.all().delete()
        for model in (AttributeValue, Attribute):
            model.objects.all().delete()
        from apps.products.models import Category, MetalColour
        Category.objects.all().delete()
        MetalColour.objects.all().delete()


class RoundTripTests(SeedTestBase):
    def test_imports_into_empty_database_then_does_nothing(self):
        make_catalogue()
        owner = User.objects.create_superuser("o@test.com", "o@test.com", "Owner-Pass-12345")
        Order.objects.create(user=owner, full_name="O", email="o@test.com", phone="1", line1="x", city="London",
                             postcode="EC1", country="UK")
        before = {m: m.objects.count() for m in (User, Product, Order, HomeSection)}
        path = self.write(dump())
        self.wipe_business_data()
        self.assertEqual((User.objects.count(), Product.objects.count()), (0, 0))

        out = self.run_import(path)
        self.assertIn("Imported", out)
        self.assertEqual({m: m.objects.count() for m in before}, before)  # nothing lost, nothing duplicated
        self.assertTrue(User.objects.get(username="o@test.com").check_password("Owner-Pass-12345"))
        self.assertEqual(Order.objects.get().user.username, "o@test.com")

        out = self.run_import(path)  # second deploy
        self.assertIn("not needed", out)
        self.assertEqual({m: m.objects.count() for m in before}, before)

    def test_with_real_data_the_seed_is_not_even_read(self):
        User.objects.create_user("c@test.com", "c@test.com", "x-Pass-12345")
        out = self.run_import("/definitely/not/there.json")
        self.assertIn("not needed", out)

    def test_new_rows_get_ids_after_the_imported_ones(self):
        if connection.vendor != "postgresql":
            self.skipTest("sequences are PostgreSQL only")
        make_catalogue()
        User.objects.create_user("c@test.com", "c@test.com", "x-Pass-12345")
        path = self.write(dump())
        top = Product.objects.order_by("-pk").first().pk
        self.wipe_business_data()
        User.objects.all().delete()
        self.run_import(path)
        from apps.products.models import Category
        new = Product.objects.create(name="After import", sku="AFTER-1", category=Category.objects.first(),
                                     regular_price=10, stock_quantity=1)
        self.assertGreater(new.pk, top)


class MigrationRowsTests(SeedTestBase):
    """Rows created by migrations in the live database must be reused, not duplicated, and ids must not clash."""

    def seed(self):
        return [
            {"model": "auth.user", "fields": {"username": "owner", "password": "!", "is_superuser": True,
                                              "groups": [], "user_permissions": []}},
            {"model": "products.attribute", "pk": 1, "fields": {"name": "Metal Colour", "slug": "metal-colour",
                                                                 "display": "swatches", "sort_order": 0}},
            {"model": "products.attribute", "pk": 50, "fields": {"name": "Stone", "slug": "stone", "sort_order": 1}},
            {"model": "products.attributevalue", "pk": 7, "fields": {"attribute": 1, "value": "Rose", "slug": "rose",
                                                                      "colour": "#E0A899"}},
            {"model": "products.attributevalue", "pk": 8, "fields": {"attribute": 50, "value": "Ruby", "slug": "ruby"}},
            {"model": "products.category", "pk": 3, "fields": {"name": "Rings", "slug": "rings", **TS}},
            {"model": "products.product", "pk": 9, "fields": {
                "name": "Ring", "slug": "ring", "sku": "R1", "category": 3, "regular_price": "100.00",
                "product_type": "variable", **TS, "variation_attributes": [1, 50], "variation_values": [7, 8]}},
        ]

    def test_existing_rows_are_matched_and_references_repointed(self):
        HomeSection.objects.all().delete()
        HomeSection.ensure_builtins()
        sections = HomeSection.objects.count()
        # What a migration might have created on the live database, with different ids:
        live_colour = Attribute.objects.create(pk=50, name="Metal Colour", slug="metal-colour", display="buttons")
        data = self.seed()
        hero = HomeSection.objects.get(kind="hero")
        data.append({"model": "website.homesection", "pk": hero.pk + 1000,
                     "fields": {"kind": "hero", "sort_order": 1, "heading": "From the old site"}})
        out = self.run_import(self.write(data))

        self.assertEqual(Attribute.objects.count(), 2)  # no duplicate "Metal Colour"
        colour = Attribute.objects.get(name="Metal Colour")
        self.assertEqual(colour.pk, live_colour.pk)
        self.assertEqual(colour.display, "swatches")  # updated with the export's values
        stone = Attribute.objects.get(name="Stone")
        self.assertNotEqual(stone.pk, 50)  # id 50 was taken by a migration row: moved, not clashed
        self.assertEqual(AttributeValue.objects.get(value="Rose").attribute, colour)
        self.assertEqual(AttributeValue.objects.get(value="Ruby").attribute, stone)
        product = Product.objects.get(sku="R1")
        self.assertEqual(set(product.variation_attributes.all()), {colour, stone})
        self.assertEqual(product.variation_values.count(), 2)
        self.assertEqual(HomeSection.objects.count(), sections)  # built-in section reused, not duplicated
        self.assertEqual(HomeSection.objects.get(kind="hero").heading, "From the old site")
        self.assertIn("got a new id", out)

    def test_any_error_rolls_everything_back(self):
        data = self.seed()
        data[-1]["fields"]["category"] = 999  # broken reference
        with self.assertRaises(CommandError) as ctx:
            self.run_import(self.write(data))
        self.assertIn("rolled back", str(ctx.exception))
        self.assertEqual((User.objects.count(), Attribute.objects.count(), Product.objects.count()), (0, 0, 0))

    def test_not_an_export_is_refused(self):
        with self.assertRaises(CommandError):
            self.run_import(self.write([{"model": "website.faq", "pk": 1, "fields": {}}]))
        with self.assertRaises(CommandError):
            self.run_import(self.write("not json"))

    def test_bucket_key_inside_public_media_is_refused(self):
        from django.test import override_settings
        from unittest import mock
        with mock.patch.dict(os.environ, {"SEED_DATA_KEY": "media/data.json"}), \
                override_settings(AWS_LOCATION="media"), \
                mock.patch("apps.website.management.commands.import_seed_once.isinstance", create=True,
                           side_effect=lambda o, c: False):
            with self.assertRaises(CommandError) as ctx:
                call_command("import_seed_once", stdout=io.StringIO())
        self.assertIn("public media folder", str(ctx.exception))

    def test_switched_off(self):
        from unittest import mock
        with mock.patch.dict(os.environ, {"SEED_IMPORT": "off"}):
            out = self.run_import("/nope.json")
        self.assertIn("skipped", out)
        self.assertFalse(Path("/nope.json").exists())
