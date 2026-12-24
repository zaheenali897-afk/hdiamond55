"""A dashboard form that can't be saved says exactly which field is wrong, and normal-size photos are accepted."""
import io
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from apps.products.models import Category, Product
from apps.products.tests.helpers import MediaTestMixin

User = get_user_model()
FORMSET = {"images-TOTAL_FORMS": "0", "images-INITIAL_FORMS": "0", "images-MIN_NUM_FORMS": "0", "images-MAX_NUM_FORMS": "1000"}


def photo(mb):
    side = int((mb * 1024 * 1024 / 3) ** 0.5)  # random pixels don't compress: PNG ≈ 3 bytes per pixel
    buf = io.BytesIO()
    Image.frombytes("RGB", (side, side), os.urandom(side * side * 3)).save(buf, "PNG")
    return SimpleUploadedFile("ring.png", buf.getvalue(), content_type="image/png")


class ProductFormErrorTests(MediaTestMixin, TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser("o@test.com", "o@test.com", "Owner-Pass-12345"))
        self.category = Category.objects.create(name="Engagement Rings")
        self.data = dict(FORMSET, name="Amara Three Stone Engagement Ring", sku="3-STONE47", category=self.category.pk,
                         product_type="simple", regular_price="1500", price_prefix="from", metal_type="18k_gold",
                         delivery_time="3–4 weeks", stock_quantity="0", is_active="on")

    def test_message_names_each_field_and_problem(self):
        r = self.client.post(reverse("dashboard:product_add"), dict(self.data, sale_price="2000", slug="amara three"),
                             follow=True)
        text = r.content.decode()
        self.assertIn("Not saved yet — please fix:", text)
        self.assertIn("<strong>Sale price</strong>: Sale price must be lower than the regular price.", text)
        self.assertIn("<strong>Slug</strong>:", text)
        self.assertFalse(Product.objects.exists())

    def test_normal_studio_photo_is_accepted(self):
        self.assertGreaterEqual(settings.MAX_IMAGE_UPLOAD_SIZE, 15 * 1024 * 1024)  # old 5 MB .env value is upgraded
        big = photo(8)
        self.assertGreater(big.size, 7 * 1024 * 1024)
        r = self.client.post(reverse("dashboard:product_add"), dict(self.data, main_image=big))
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Product.objects.get(sku="3-STONE47").main_image)

    def test_too_large_photo_is_explained(self):
        with self.settings(MAX_IMAGE_UPLOAD_SIZE=1024 * 1024):
            r = self.client.post(reverse("dashboard:product_add"), dict(self.data, main_image=photo(2)), follow=True)
        self.assertContains(r, "<strong>Main image</strong>: Image is too large. Maximum size is 1 MB.")
        self.assertContains(r, "Pictures you chose must be chosen again")


class VariableProductAndGalleryTests(MediaTestMixin, TestCase):
    def setUp(self):
        from django.core.management import call_command
        call_command("setup_site", "--no-products", stdout=io.StringIO())
        self.client.force_login(User.objects.create_superuser("o@test.com", "o@test.com", "Owner-Pass-12345"))
        from apps.products.models import MetalColour, RingSize
        self.data = dict(FORMSET, name="Amara Three Stone Engagement Ring", sku="3-STONE47",
                         category=Category.objects.first().pk, product_type="variable", regular_price="1500",
                         price_prefix="from", metal_type="18k_gold", delivery_time="3–4 weeks", stock_quantity="0",
                         is_active="on", metal_colours=list(MetalColour.objects.values_list("pk", flat=True)),
                         ring_sizes=list(RingSize.objects.values_list("pk", flat=True)[:4]))

    def test_setup_provides_metal_colour_and_ring_size_attributes_once(self):
        from django.core.management import call_command
        from apps.products.models import Attribute, ProductVariation
        # Diamond shapes are an attribute too (its values are the shapes of the "Diamond shapes" list),
        # and the last four belong to the mega menu.
        names = ["Diamond Shape", "Diamond type", "Gemstone", "Metal Colour", "Ring Size", "Setting style", "Stone colour"]
        self.assertEqual(sorted(Attribute.objects.values_list("name", flat=True)), names)
        self.assertEqual(Attribute.objects.get(name="Metal Colour").values.count(), 3)
        self.assertTrue(Attribute.objects.get(name="Diamond Shape").is_diamond_shape)
        call_command("setup_site", stdout=io.StringIO())
        self.assertEqual(Attribute.objects.count(), len(names))
        self.assertEqual(ProductVariation.objects.count(), 0)  # never created automatically

    def woo(self, rows, values, **extra):
        """POST data like the WooCommerce-style page: ticked values + variation rows."""
        data = dict(self.data, variation_values=[v.pk for v in values], **extra)
        data.update({"variations-TOTAL_FORMS": str(len(rows)), "variations-INITIAL_FORMS": "0",
                     "variations-MIN_NUM_FORMS": "0", "variations-MAX_NUM_FORMS": "1000"})
        for i, row in enumerate(rows):
            for key, value in row.items():
                data[f"variations-{i}-{key}"] = value
        return data

    def values(self):
        from apps.products.models import Attribute
        colour, size = Attribute.objects.get(name="Metal Colour"), Attribute.objects.get(name="Ring Size")
        return colour, size, list(colour.values.all()), list(size.values.all())

    def row(self, colour, size, c, z, price="1500", **extra):
        return dict({f"attr_{colour.pk}": c.pk, f"attr_{size.pk}": z.pk, "regular_price": price, "sale_price": "",
                     "stock_quantity": "0", "availability": "made_to_order", "is_active": "on", "sku": "",
                     "description": "", "sort_order": "0"}, **extra)

    def test_woocommerce_style_create_with_generated_rows(self):
        colour, size, colours, sizes = self.values()
        rows = [self.row(colour, size, colours[0], sizes[4]), self.row(colour, size, colours[1], sizes[4], price="1700")]
        r = self.client.post(reverse("dashboard:product_add"), self.woo(rows, colours[:2] + [sizes[4]]))
        product = Product.objects.get(sku="3-STONE47")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(product.variations.count(), 2)
        self.assertEqual(sorted(product.variation_attributes.values_list("name", flat=True)), ["Metal Colour", "Ring Size"])
        skus = sorted(product.variations.values_list("sku", flat=True))
        self.assertEqual(skus, ["3-STONE47-18K-ROSE-GOLD-F", "3-STONE47-18K-YELLOW-GOLD-F"])
        self.assertEqual(product.regular_price, 1500)  # "from" price = cheapest variation
        self.assertTrue(all(v.is_purchasable for v in product.variations.all()))

    def test_rows_without_price_or_duplicates_are_explained(self):
        colour, size, colours, sizes = self.values()
        r = self.client.post(reverse("dashboard:product_add"),
                             self.woo([self.row(colour, size, colours[0], sizes[0], price="")], colours[:1] + sizes[:1]), follow=True)
        self.assertContains(r, "<strong>Variation 1 – Regular price</strong>: Enter a price")
        rows = [self.row(colour, size, colours[0], sizes[0]), self.row(colour, size, colours[0], sizes[0])]
        r = self.client.post(reverse("dashboard:product_add"), self.woo(rows, colours[:1] + sizes[:1]), follow=True)
        self.assertContains(r, "Variations 1 and 2 have the same options")
        self.assertFalse(Product.objects.exists())

    def test_edit_removes_and_adds_rows_and_typed_values_are_created(self):
        colour, size, colours, sizes = self.values()
        self.client.post(reverse("dashboard:product_add"),
                         self.woo([self.row(colour, size, colours[0], sizes[0]), self.row(colour, size, colours[1], sizes[0])],
                                  colours[:2] + sizes[:1]))
        product = Product.objects.get(sku="3-STONE47")
        first, second = product.variations.order_by("pk")
        data = self.woo([], colours[:2] + sizes[:1], **{f"new_values_{colour.pk}": "Platinum"})
        data.update({"variations-TOTAL_FORMS": "3", "variations-INITIAL_FORMS": "2"})
        for i, v in enumerate((first, second)):
            for key, value in self.row(colour, size, *(v.sorted_values), price=str(v.regular_price), sku=v.sku).items():
                data[f"variations-{i}-{key}"] = value
            data[f"variations-{i}-id"] = v.pk
        data["variations-0-DELETE"] = "on"
        for key, value in self.row(colour, size, colours[2], sizes[0], price="1600").items():
            data[f"variations-2-{key}"] = value
        r = self.client.post(reverse("dashboard:product_edit", args=[product.pk]), data)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(sorted(product.variations.values_list("regular_price", flat=True)), [1500, 1600])
        self.assertFalse(product.variations.filter(pk=first.pk).exists())
        self.assertTrue(product.variation_values.filter(value="Platinum").exists())  # typed value created and ticked

    def test_simple_product_ignores_variation_rows(self):
        r = self.client.post(reverse("dashboard:product_add"), dict(self.data, product_type="simple",
                             **{"variations-TOTAL_FORMS": "1", "variations-INITIAL_FORMS": "0", "variations-0-regular_price": ""}))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Product.objects.get(sku="3-STONE47").variations.count(), 0)

    def test_variable_product_with_nothing_to_use_explains_simple_product(self):
        data = dict(self.data, metal_colours=[], ring_sizes=[])
        r = self.client.post(reverse("dashboard:product_add"), data, follow=True)
        self.assertContains(r, "Under Attributes, tick the values")
        self.assertFalse(Product.objects.exists())

    def test_several_gallery_photos_are_saved_and_more_than_ten_refused(self):
        def jpg(i):
            buf = io.BytesIO()
            Image.new("RGB", (40, 40), (i * 20, 100, 100)).save(buf, "JPEG")
            return SimpleUploadedFile(f"g{i}.jpg", buf.getvalue(), content_type="image/jpeg")
        data = dict(self.data, product_type="simple", gallery_upload=[jpg(i) for i in range(5)])
        self.client.post(reverse("dashboard:product_add"), data)
        self.assertEqual(Product.objects.get(sku="3-STONE47").images.count(), 5)
        data = dict(self.data, product_type="simple", sku="3-STONE48", name="Other", gallery_upload=[jpg(i) for i in range(11)])
        r = self.client.post(reverse("dashboard:product_add"), data, follow=True)
        self.assertContains(r, "at most 10 photos")
        self.assertFalse(Product.objects.filter(sku="3-STONE48").exists())
