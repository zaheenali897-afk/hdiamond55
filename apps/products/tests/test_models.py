from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.products.models import Category, Product, ProductImage

from .helpers import MediaTestMixin, make_catalogue, make_image


class ProductModelTests(MediaTestMixin, TestCase):
    def setUp(self):
        self.cat, self.yellow, self.rose, self.product = make_catalogue()

    def test_slug_and_sku_are_normalised(self):
        self.assertEqual(self.product.slug, "amelina-solitaire-engagement-ring")
        self.assertEqual(self.product.sku, "005-ROUND")

    def test_duplicate_names_get_unique_slugs(self):
        p2 = Product.objects.create(name=self.product.name, sku="X-2", category=self.cat, regular_price=10)
        self.assertEqual(p2.slug, "amelina-solitaire-engagement-ring-2")

    def test_sale_price_must_be_lower(self):
        self.product.sale_price = Decimal("1200")
        with self.assertRaises(ValidationError):
            self.product.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.product.save()  # database constraint also blocks it

    def test_current_price_uses_sale_price(self):
        self.product.sale_price = Decimal("999")
        self.assertTrue(self.product.is_on_sale)
        self.assertEqual(self.product.current_price, Decimal("999"))

    def test_colour_gallery_includes_shared_images(self):
        ProductImage.objects.create(product=self.product, metal_colour=self.yellow, image=make_image("y.jpg"))
        ProductImage.objects.create(product=self.product, metal_colour=self.rose, image=make_image("r.jpg"))
        ProductImage.objects.create(product=self.product, image=make_image("shared.jpg"))
        self.assertEqual(self.product.images_for_colour(self.yellow).count(), 2)
        self.assertEqual(self.product.images_for_colour(self.rose).count(), 2)

    def test_deleting_image_removes_file(self):
        img = ProductImage.objects.create(product=self.product, image=make_image("gone.jpg"))
        storage, name = img.image.storage, img.image.name
        self.assertTrue(storage.exists(name))
        img.delete()
        self.assertFalse(storage.exists(name))

    def test_category_cannot_be_its_own_parent(self):
        self.cat.parent = self.cat
        with self.assertRaises(ValidationError):
            self.cat.full_clean()

    def test_duplicate_top_level_category_rejected(self):
        with self.assertRaises(ValidationError):
            Category(name="engagement rings").full_clean()
