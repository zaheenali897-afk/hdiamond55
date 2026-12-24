"""The second “Asscher” diamond shape: merged into the original, and never added again."""
import importlib

from django.apps import apps
from django.test import TestCase

from apps.megamenu.default_menus import _values
from apps.megamenu.models import MegaMenu, MegaMenuColumn, MegaMenuItem
from apps.products.models import Attribute, AttributeValue, Category, DiamondShape, Product, ProductVariation
from apps.products.shapes import shape_values, sync_diamond_shapes

merge = importlib.import_module("apps.megamenu.migrations.0003_merge_duplicate_asscher").forwards


class ShapeMergeTests(TestCase):
    def setUp(self):
        self.shape = Attribute.objects.create(name="Diamond Shape", is_diamond_shape=True)
        self.original = AttributeValue.objects.create(attribute=self.shape, value="Assher", slug="asscher",
                                                      image="attributes/assher.avif", sort_order=1)

    def second(self, **extra):
        return AttributeValue.objects.create(attribute=self.shape, value="Asscher", slug="asscher-2", sort_order=10, **extra)

    def test_merge_keeps_the_original_and_moves_every_link(self):
        second = self.second()
        column = MegaMenuColumn.objects.create(menu=MegaMenu.objects.create(name="Rings"), heading="By shape")
        item = MegaMenuItem.objects.create(column=column, title="Asscher", shape=second)
        product = Product.objects.create(name="Ring", sku="R", category=Category.objects.create(name="Rings"),
                                         regular_price=1, product_type="variable")
        product.variation_values.add(second)
        variation = ProductVariation.objects.create(product=product, sku="R-1", regular_price=1)
        variation.attribute_values.add(second)
        merge(apps, None)
        merge(apps, None)  # again: nothing left to do
        self.original.refresh_from_db()
        item.refresh_from_db()
        self.assertEqual((self.original.value, self.original.slug, self.original.image.name, self.original.sort_order),
                         ("Asscher", "asscher", "attributes/assher.avif", 1))
        self.assertEqual(shape_values(), [self.original])
        self.assertEqual(item.shape, self.original)
        self.assertEqual(list(product.variation_values.all()), [self.original])
        self.assertEqual(list(variation.attribute_values.all()), [self.original])

    def test_other_websites_are_left_alone(self):
        merge(apps, None)
        self.assertEqual(AttributeValue.objects.get().value, "Assher")
        self.second(image="attributes/own.avif")
        merge(apps, None)
        self.assertEqual(AttributeValue.objects.count(), 2)

    def test_a_renamed_shape_is_not_added_again(self):
        DiamondShape.objects.create(name="Asscher")
        sync_diamond_shapes(Attribute, AttributeValue, DiamondShape, Product)
        self.assertEqual(_values(AttributeValue, self.shape, ["Asscher"]), {"Asscher": self.original})
        self.assertEqual(AttributeValue.objects.count(), 1)
