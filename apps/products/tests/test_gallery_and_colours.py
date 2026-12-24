"""Product page: the dashboard's gallery photos below the main photo, and the metal colour dropdown."""
import json
import re
from decimal import Decimal

from django.test import TestCase

from apps.products.models import (
    Attribute,
    AttributeValue,
    Product,
    ProductImage,
    ProductVariation,
    VariationImage,
)

from .helpers import MediaTestMixin, make_catalogue, make_image

GOLDS = ["18K Yellow Gold", "18K Rose Gold", "18K White Gold"]


def names(photos):
    """File names without the folder and the suffix Django adds."""
    return [re.sub(r"(_[A-Za-z0-9]{7})?\.jpg$", "", p["src"].rsplit("/", 1)[-1]) for p in photos]


class VariableProductGalleryTests(MediaTestMixin, TestCase):
    """The set-up of the live shop: gallery photos tagged per colour, and one image on each colour's variation."""

    def setUp(self):
        cat, self.yellow, self.rose, _ = make_catalogue()
        self.product = Product.objects.create(name="Valeria", sku="VAL", category=cat, regular_price=Decimal("1195"),
                                              product_type=Product.ProductType.VARIABLE,
                                              main_image=make_image("gold-1.jpg"))
        self.metal, _ = Attribute.objects.get_or_create(name="Metal Colour", defaults={"display": "swatches"})
        self.product.variation_attributes.add(self.metal)
        self.values, self.variations = {}, {}
        for i, gold in enumerate(GOLDS):
            value, _ = AttributeValue.objects.get_or_create(attribute=self.metal, value=gold, defaults={"sort_order": i})
            var = ProductVariation.objects.create(product=self.product, sku=f"VAL-{i}", regular_price=Decimal("1195"),
                                                  availability=ProductVariation.Availability.MADE_TO_ORDER)
            var.attribute_values.add(value)
            self.values[gold], self.variations[gold] = value, var
        for n in (1, 3, 4):
            self.photo(f"gold-{n}.jpg", self.yellow, n)
        self.photo("gold-2.jpg", self.yellow, 9, is_featured=True, alt_text="Valeria from above")
        self.photo("rose-1.jpg", self.rose, 1)
        self.photo("rose-2.jpg", self.rose, 2)

    def photo(self, name, colour, order, **extra):
        return ProductImage.objects.create(product=self.product, metal_colour=colour, sort_order=order,
                                           image=make_image(name), **extra)

    def set_image(self, gold, name):
        var = self.variations[gold]
        var.image = make_image(name)
        var.save()

    def page(self):
        r = self.client.get(self.product.get_absolute_url())
        html = r.content.decode()
        self.media = json.loads(re.search(r'id="pdp-media"[^>]*>(.*?)</script>', html, re.S).group(1))
        return r, html

    def shown(self, gold):
        return names(self.media["variations"].get(str(self.variations[gold].pk), []))

    def test_variation_image_does_not_replace_the_colours_gallery(self):
        self.set_image("18K Yellow Gold", "gold-1.jpg")   # the same picture as in the gallery: not shown twice
        self.set_image("18K Rose Gold", "rose-2.jpg")
        self.page()
        self.assertEqual(self.shown("18K Yellow Gold"), ["gold-2", "gold-1", "gold-3", "gold-4"])  # featured first
        self.assertEqual(self.shown("18K Rose Gold"), ["rose-1", "rose-2"])

    def test_a_variation_image_missing_from_the_gallery_joins_it(self):
        self.set_image("18K Yellow Gold", "gold-9.jpg")
        self.set_image("18K Rose Gold", "rose-9.jpg")
        self.page()
        self.assertEqual(self.shown("18K Yellow Gold"), ["gold-2", "gold-9", "gold-1", "gold-3", "gold-4"])
        self.assertEqual(self.shown("18K Rose Gold"), ["rose-9", "rose-1", "rose-2"])

    def test_colour_without_gallery_photos_shows_only_its_variation_image(self):
        self.set_image("18K White Gold", "white-1.jpg")
        self.page()
        self.assertEqual(self.shown("18K White Gold"), ["white-1"])

    def test_a_variations_own_gallery_is_kept_as_it_is(self):
        self.set_image("18K Rose Gold", "own-1.jpg")
        VariationImage.objects.create(variation=self.variations["18K Rose Gold"], image=make_image("own-2.jpg"))
        self.page()
        self.assertEqual(self.shown("18K Rose Gold"), ["own-1", "own-2"])

    def test_with_more_options_the_combinations_own_image_leads(self):
        shape = Attribute.objects.create(name="Cut", display="buttons")
        oval = AttributeValue.objects.create(attribute=shape, value="Oval")
        self.product.variation_attributes.add(shape)
        self.variations["18K Yellow Gold"].attribute_values.add(oval)
        self.set_image("18K Yellow Gold", "gold-3.jpg")
        self.page()
        self.assertEqual(self.shown("18K Yellow Gold"), ["gold-3", "gold-2", "gold-1", "gold-4"])

    def test_shared_photos_follow_every_tagged_colour(self):
        self.photo("box.jpg", None, 20)
        self.set_image("18K Rose Gold", "rose-1.jpg")
        self.page()
        self.assertEqual(self.shown("18K Rose Gold"), ["rose-1", "rose-2", "box"])

    def test_page_shows_main_photo_and_every_thumbnail_of_the_selected_colour(self):
        self.set_image("18K Yellow Gold", "gold-1.jpg")
        r, html = self.page()
        self.assertEqual(names(r.context["initial_gallery"]), ["gold-2", "gold-1", "gold-3", "gold-4"])
        self.assertEqual(html.count('class="pdp-thumb'), 5)   # the row itself + 4 photos
        main = re.search(r'id="pdpMainImage" src="([^"]+)" alt="([^"]+)"', html)
        self.assertIn("gold-2", main.group(1))
        self.assertEqual(main.group(2), "Valeria from above")   # the alt text typed in the dashboard

    def test_colour_dropdown_lists_the_products_own_colours(self):
        _, html = self.page()
        dropdown = re.search(r"<select[^>]*data-colour-select.*?</select>", html, re.S).group(0)
        self.assertEqual(re.findall(r">([^<>]+)</option>", dropdown), GOLDS)
        self.assertIn(f'value="{self.values[GOLDS[0]].pk}" selected', dropdown)
        ProductVariation.objects.filter(pk=self.variations["18K White Gold"].pk).update(is_active=False)
        self.assertNotIn("18K White Gold</option>", self.page()[1])

    def test_metal_colour_set_to_dropdown_in_the_dashboard_also_switches_photos(self):
        Attribute.objects.filter(pk=self.metal.pk).update(display="dropdown")
        r, html = self.page()
        self.assertIn('data-colour-key="18k rose gold"', html)
        self.assertNotIn("data-colour-select", html)   # one dropdown, not two
        self.assertEqual(names(r.context["initial_gallery"])[0], "gold-2")
        self.assertIn(self.values[GOLDS[0]].pk, r.context["preselected"])


class SimpleProductColourTests(MediaTestMixin, TestCase):
    def test_simple_product_has_the_dropdown_too(self):
        _, yellow, rose, product = make_catalogue()
        ProductImage.objects.create(product=product, metal_colour=rose, image=make_image("r.jpg"))
        html = self.client.get(product.get_absolute_url()).content.decode()
        dropdown = re.search(r'<select[^>]*id="colourSelect".*?</select>', html, re.S).group(0)
        self.assertEqual(re.findall(r">([^<>]+)</option>", dropdown), ["18K Yellow Gold", "18K Rose Gold"])

    def test_product_without_photos_still_opens(self):
        _, _, _, product = make_catalogue()
        html = self.client.get(product.get_absolute_url()).content.decode()
        self.assertIn('id="pdpMain" aria-label="Zoom photo" hidden', html)
