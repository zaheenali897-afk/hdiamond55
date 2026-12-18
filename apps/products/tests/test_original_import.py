"""The products from the owner's original HTML: parsing, the safe one-time import, pictures, and the whole
shopping flow (homepage → product page → colour & size → bag → checkout → cancel) with those products."""
import io
import shutil
import tempfile
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from apps.appointments.models import Appointment
from apps.orders.models import Order
from apps.products.models import (
    Category, MetalColour, OriginalProductImport, Product, ProductImage, Review, RingSize,
)
from apps.products.original_catalogue import load_catalogue
from apps.products.tests.helpers import MediaTestMixin

User = get_user_model()
SOURCE = Path(settings.BASE_DIR) / "original-site"
PICTURES = ["1789740463860-005-ROUND-Gold-1.jpg", "1789740463877-005-ROUND-Gold-2.jpg",
            "1789740463884-005-ROUND-Gold-3.jpg", "1789740463902-005-ROUND-Gold-4.jpg", "style-trilogy-BUG4BXa5.jpg"]
CHECKOUT = {"full_name": "Sam Doe", "email": "sam@test.com", "phone": "0770", "line1": "1 Street", "city": "London",
            "postcode": "EC1N 8DL", "country": "United Kingdom", "payment_method": "cod", "billing_same_as_shipping": "on"}


def run(*args):
    out = io.StringIO()
    call_command("import_original_products", *args, stdout=out)
    return out.getvalue()


class ParseOriginalHTMLTests(TestCase):
    def test_eight_cards_are_two_products_with_html_values_only(self):
        products = {p.key: p for p in load_catalogue(SOURCE)}
        self.assertEqual(len(products), 2)
        amelina = products["amelina-solitaire-engagement-ring"]
        self.assertEqual(amelina.name, "Amelina Solitaire Engagement Ring")
        self.assertEqual((amelina.sku, amelina.sku_from_html), ("005-ROUND", True))
        self.assertEqual((amelina.price, amelina.price_prefix), (Decimal("1195"), "from"))
        self.assertEqual(amelina.short_description,
                         "The Amelina Solitaire engagement ring in 18k yellow gold with a round diamond.")
        self.assertIn("handcrafted solitaire engagement ring from our Hatton Garden workshop", amelina.description)
        self.assertIn("Choose your centre diamond to complete the design.", amelina.description)
        self.assertEqual(amelina.ring_sizes, ["D", "D 1/2", "E", "E 1/2", "F"])  # "I don't know" is not a size
        self.assertEqual(set(amelina.metal_colours), {"18K Yellow Gold", "18K Rose Gold", "18K White Gold"})
        self.assertEqual((amelina.diamond_shape, amelina.delivery_time, amelina.card_count), ("Round", "3–4 weeks", 4))
        self.assertEqual(amelina.main_image, "1789740463860-005-ROUND-Gold-1.jpg")
        self.assertEqual(amelina.gallery, PICTURES[:4])
        self.assertTrue(amelina.is_featured)
        valeria = products["valeria-oval-solitaire-engagement-ring"]
        self.assertEqual(valeria.name, "Valeria Oval Solitaire Engagement Ring")
        self.assertFalse(valeria.sku_from_html)  # no SKU in the HTML -> marked placeholder
        self.assertEqual((valeria.ring_sizes, valeria.delivery_time, valeria.description), ([], "", ""))
        self.assertEqual((valeria.diamond_shape, valeria.main_image), ("Oval", "style-trilogy-BUG4BXa5.jpg"))
        self.assertTrue(valeria.is_new_arrival)


class ImportTests(MediaTestMixin, TestCase):
    def setUp(self):
        super_setup = getattr(super(), "setUp", None)
        if super_setup:
            super_setup()
        self.pictures = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.pictures, ignore_errors=True)

    def add_pictures(self, names=PICTURES):
        for n, name in enumerate(names):
            Image.new("RGB", (40, 40), (180, 140 + n * 10, 90)).save(self.pictures / name, "JPEG")

    def test_import_creates_two_products_and_nothing_else(self):
        out = run("--images", str(self.pictures))
        self.assertIn("Created 2, updated 0, skipped 0", out)
        self.assertIn("not found", out)  # pictures not copied yet -> listed
        amelina = Product.objects.get(sku="005-ROUND")
        self.assertEqual(amelina.name, "Amelina Solitaire Engagement Ring")
        self.assertEqual((amelina.regular_price, amelina.price_prefix, amelina.sale_price), (Decimal("1195.00"), "from", None))
        self.assertEqual(amelina.category.name, "Engagement Rings")
        self.assertEqual(sorted(amelina.ring_sizes.values_list("name", flat=True)), ["D", "D 1/2", "E", "E 1/2", "F"])
        self.assertEqual(amelina.metal_colours.count(), 3)
        self.assertEqual(amelina.default_colour.name, "18K Yellow Gold")
        self.assertEqual((amelina.diamond_shape.name, amelina.delivery_time), ("Round", "3–4 weeks"))
        self.assertTrue(amelina.made_to_order and amelina.is_active and amelina.is_featured)
        valeria = Product.objects.get(name="Valeria Oval Solitaire Engagement Ring")
        self.assertEqual((valeria.delivery_time, valeria.ring_sizes.count()), ("", 0))  # not invented
        self.assertEqual(Product.objects.count(), 2)
        self.assertEqual((User.objects.count(), Order.objects.count(), Review.objects.count(),
                          Appointment.objects.count()), (0, 0, 0, 0))

    def test_running_again_never_duplicates(self):
        run("--images", str(self.pictures))
        out = run("--images", str(self.pictures))
        self.assertIn("Created 0, updated 0, skipped 2", out)
        self.assertEqual(Product.objects.count(), 2)

    def test_dry_run_saves_nothing(self):
        run("--dry-run", "--images", str(self.pictures))
        self.assertEqual((Product.objects.count(), OriginalProductImport.objects.count()), (0, 0))

    def test_existing_products_are_protected(self):
        cat = Category.objects.create(name="Rings")
        mine = Product.objects.create(name="My own ring", sku="005-ROUND", category=cat, regular_price=Decimal("999"))
        same_name = Product.objects.create(name="Valeria Oval Solitaire Engagement Ring", sku="MINE-2", category=cat,
                                           regular_price=Decimal("10"))
        out = run("--images", str(self.pictures))
        self.assertIn("Created 0, updated 0, skipped 2", out)
        mine.refresh_from_db()
        same_name.refresh_from_db()
        self.assertEqual((mine.name, mine.regular_price), ("My own ring", Decimal("999.00")))
        self.assertEqual(same_name.regular_price, Decimal("10.00"))
        self.assertEqual(Product.objects.count(), 2)

    def test_pictures_attached_once_and_later_when_copied(self):
        run("--images", str(self.pictures))
        self.add_pictures()
        out = run("--images", str(self.pictures))
        self.assertIn("added 5 picture(s)", out)  # Amelina: main + 4 gallery
        amelina = Product.objects.get(sku="005-ROUND")
        self.assertTrue(amelina.main_image)
        self.assertEqual(amelina.images.count(), 4)
        self.assertTrue(amelina.main_image.storage.exists(amelina.main_image.name))
        valeria = Product.objects.get(sku="HD-VALERIA-OVAL-SOLITAIRE")
        self.assertEqual((bool(valeria.main_image), valeria.images.count()), (True, 4))
        # a removed picture is never re-added, and nothing is duplicated
        amelina.images.first().delete()
        out = run("--images", str(self.pictures))
        self.assertEqual(Product.objects.get(sku="005-ROUND").images.count(), 3)
        self.assertIn("Created 0", out)

    def test_edited_or_deleted_products_are_left_alone(self):
        run("--images", str(self.pictures))
        amelina = Product.objects.get(sku="005-ROUND")
        amelina.name = "Amelina (edited)"
        amelina.save()
        Product.objects.get(sku="HD-VALERIA-OVAL-SOLITAIRE").delete()
        self.add_pictures()
        out = run("--images", str(self.pictures))
        self.assertIn("deleted after a previous import", out)
        amelina.refresh_from_db()
        # Your edits stay; pictures only go into EMPTY places (no main picture, no gallery yet)
        self.assertEqual((amelina.name, bool(amelina.main_image), amelina.images.count()), ("Amelina (edited)", True, 4))
        self.assertTrue(OriginalProductImport.objects.get(key="amelina-solitaire-engagement-ring").product_was_edited)
        self.assertFalse(Product.objects.filter(name__startswith="Valeria").exists())

    def test_edited_product_with_own_gallery_gets_no_original_gallery(self):
        run("--images", str(self.pictures))
        amelina = Product.objects.get(sku="005-ROUND")
        own = self.pictures / "mine.jpg"
        Image.new("RGB", (40, 40), (1, 2, 3)).save(own, "JPEG")
        from django.core.files import File
        with own.open("rb") as fh:
            img = ProductImage(product=amelina)
            img.image.save("mine.jpg", File(fh), save=True)
        amelina.name = "Amelina (mine)"
        amelina.save()
        self.add_pictures()
        run("--images", str(self.pictures))
        self.assertEqual(list(amelina.images.values_list("image", flat=True))[0].split("/")[-1][:4], "mine")
        self.assertEqual(amelina.images.count(), 1)

    def test_setup_site_imports_once_and_can_skip(self):
        call_command("setup_site", "--no-products", stdout=io.StringIO())
        self.assertEqual(Product.objects.count(), 0)
        call_command("setup_site", stdout=io.StringIO())
        self.assertEqual(Product.objects.count(), 2)
        call_command("setup_site", stdout=io.StringIO())
        self.assertEqual(Product.objects.count(), 2)

    def test_old_data_cleanup_never_deletes_imported_products(self):
        run("--images", str(self.pictures))
        call_command("purge_demo_data", "--starter-products", "--confirm", stdout=io.StringIO())
        self.assertTrue(Product.objects.filter(sku="005-ROUND").exists())


class ImportedProductShoppingTests(MediaTestMixin, TestCase):
    def setUp(self):
        call_command("setup_site", stdout=io.StringIO())  # loads site content + imports the original products
        self.amelina = Product.objects.get(sku="005-ROUND")
        self.valeria = Product.objects.get(sku="HD-VALERIA-OVAL-SOLITAIRE")
        self.yellow = MetalColour.objects.get(name="18K Yellow Gold")
        self.rose = MetalColour.objects.get(name="18K Rose Gold")
        self.size_e = RingSize.objects.get(name="E 1/2")

    def test_homepage_sections_show_the_imported_products(self):
        html = self.client.get("/").content.decode()
        self.assertIn("The Amelina Solitaire engagement ring in 18k yellow gold with a round diamond.", html)
        self.assertIn("The Valeria Oval Solitaire engagement ring in 18k yellow gold with an oval diamond.", html)
        self.assertIn(self.amelina.get_absolute_url(), html)
        self.assertIn("1,195", html)

    def test_product_page_shows_html_details_colours_and_sizes(self):
        r = self.client.get(self.amelina.get_absolute_url())
        self.assertContains(r, "Amelina Solitaire Engagement Ring")
        self.assertContains(r, "005-ROUND")
        self.assertContains(r, "Choose your centre diamond to complete the design.")
        for text in ["18K Yellow Gold", "18K Rose Gold", "18K White Gold", "E 1/2", "I don't know", "3–4 weeks"]:
            self.assertContains(r, text)
        self.assertContains(self.client.get("/shop/"), "Amelina Solitaire Engagement Ring")

    def test_add_to_bag_checkout_and_cancel_without_creating_stock(self):
        self.client.post(reverse("cart:add", args=[self.amelina.pk]),
                         {"colour": self.rose.pk, "size": self.size_e.pk, "quantity": 2})
        bag = self.client.get(reverse("cart:detail"))
        self.assertContains(bag, "18K Rose Gold")
        self.assertContains(bag, "2,390")  # 2 × £1,195
        r = self.client.post(reverse("orders:checkout"), CHECKOUT)
        self.assertEqual(r.status_code, 302)
        order = Order.objects.get()
        item = order.items.get()
        self.assertEqual((item.sku, item.metal_colour, item.ring_size, item.quantity, item.unit_price),
                         ("005-ROUND", "18K Rose Gold", "E 1/2", 2, Decimal("1195.00")))
        self.assertEqual(item.stock_taken, 0)  # made to order, nothing on the shelf
        self.amelina.refresh_from_db()
        self.assertEqual(self.amelina.stock_quantity, 0)  # never negative
        order.restore_stock()
        self.amelina.refresh_from_db()
        self.assertEqual(self.amelina.stock_quantity, 0)  # cancelling doesn't invent stock

    def test_stock_is_used_first_and_only_that_comes_back(self):
        Product.objects.filter(pk=self.amelina.pk).update(stock_quantity=1)
        self.client.post(reverse("cart:add", args=[self.amelina.pk]),
                         {"colour": self.yellow.pk, "size": self.size_e.pk, "quantity": 3})
        self.client.post(reverse("orders:checkout"), CHECKOUT)
        item = Order.objects.get().items.get()
        self.assertEqual(item.stock_taken, 1)
        self.amelina.refresh_from_db()
        self.assertEqual(self.amelina.stock_quantity, 0)
        Order.objects.get().restore_stock()
        self.amelina.refresh_from_db()
        self.assertEqual(self.amelina.stock_quantity, 1)

    def test_not_made_to_order_and_no_stock_cannot_be_bought(self):
        Product.objects.filter(pk=self.amelina.pk).update(made_to_order=False)
        self.client.post(reverse("cart:add", args=[self.amelina.pk]),
                         {"colour": self.yellow.pk, "size": self.size_e.pk, "quantity": 1})
        self.assertNotContains(self.client.get(reverse("cart:detail")), "005-ROUND")

    def test_wishlist_and_dashboard_management(self):
        user = User.objects.create_user("c@test.com", "c@test.com", "Customer-Pass-123")
        self.client.force_login(user)
        self.client.post(reverse("wishlist:toggle", args=[self.valeria.pk]))
        self.assertContains(self.client.get(reverse("wishlist:list")), "Valeria Oval Solitaire")
        owner = User.objects.create_superuser("o@test.com", "o@test.com", "Owner-Pass-12345")
        self.client.force_login(owner)
        self.assertContains(self.client.get(reverse("dashboard:product_list")), "005-ROUND")
        r = self.client.get(reverse("dashboard:product_edit", args=[self.amelina.pk]))
        self.assertContains(r, 'name="made_to_order"')
