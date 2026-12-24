"""WooCommerce-style upgrade: server-side variation generation, variation galleries and colour photos, sale dates,
drafts, duplicates, tags, stones in the bag and orders, product page settings, homepage card data."""
import io
import json
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.orders.models import Order
from apps.products.models import (
    Attribute, Category, MetalColour, Product, ProductImage, ProductVariation, StoneOption, Tag, VariationImage,
)
from apps.products.tests.helpers import MediaTestMixin
from apps.website.models import HomePage, HomeProductCard, SiteSettings

User = get_user_model()
FORMSETS = {"images-TOTAL_FORMS": "0", "images-INITIAL_FORMS": "0", "images-MIN_NUM_FORMS": "0",
            "images-MAX_NUM_FORMS": "1000", "variations-TOTAL_FORMS": "0", "variations-INITIAL_FORMS": "0",
            "variations-MIN_NUM_FORMS": "0", "variations-MAX_NUM_FORMS": "1000"}
CHECKOUT = {"full_name": "Sam Doe", "email": "sam@test.com", "phone": "0770", "line1": "1 Street", "city": "London",
            "postcode": "EC1N 8DL", "country": "United Kingdom", "payment_method": "cod", "billing_same_as_shipping": "on"}


def jpg(name="p.jpg", colour=(200, 150, 90)):
    buf = io.BytesIO()
    Image.new("RGB", (30, 30), colour).save(buf, "JPEG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


class Base(MediaTestMixin, TestCase):
    def setUp(self):
        call_command("setup_site", "--no-products", stdout=io.StringIO())
        self.owner = User.objects.create_superuser("o@test.com", "o@test.com", "Owner-Pass-12345")
        self.client.force_login(self.owner)
        self.category = Category.objects.first()
        self.colour = Attribute.objects.get(name="Metal Colour")
        self.size = Attribute.objects.get(name="Ring Size")
        self.golds = list(self.colour.values.all())
        self.sizes = list(self.size.values.all())

    def post_product(self, **extra):
        data = dict(FORMSETS, name="Tabitha Side Stone Engagement Ring", sku="SSRG002", category=self.category.pk,
                    product_type="variable", price_prefix="from", metal_type="18k_gold", delivery_time="3–4 weeks",
                    stock_quantity="0", is_active="on")
        data.update(extra)
        return self.client.post(reverse("dashboard:product_add") if "pk" not in extra else
                                reverse("dashboard:product_edit", args=[extra.pop("pk")]), data)


class GenerateVariationsTests(Base):
    def test_generate_saves_every_combination_once(self):
        values = [v.pk for v in self.golds[:2] + self.sizes[:3]]
        r = self.post_product(variation_values=values, generate_variations="1", generate_price="1434")
        product = Product.objects.get(sku="SSRG002")
        self.assertRedirects(r, reverse("dashboard:product_edit", args=[product.pk]) + "#variations",
                             fetch_redirect_response=False)
        self.assertEqual(product.variations.count(), 6)  # 2 colours x 3 sizes, saved in the database
        self.assertTrue(all(v.regular_price == Decimal("1434") and v.is_purchasable for v in product.variations.all()))
        combos = {frozenset(v.attribute_values.values_list("pk", flat=True)) for v in product.variations.all()}
        self.assertEqual(len(combos), 6)
        # one more size, generate again: only the 2 missing combinations are added
        data = dict(variation_values=values + [self.sizes[3].pk], generate_variations="1", generate_price="1500",
                    name=product.name, sku=product.sku)
        data.update({"variations-TOTAL_FORMS": "0"})
        self.post_product(pk=product.pk, **data)
        self.assertEqual(product.variations.count(), 8)
        self.assertEqual(product.variations.filter(regular_price=1500).count(), 2)

    def test_generate_needs_a_price(self):
        r = self.post_product(variation_values=[self.golds[0].pk], generate_variations="1", generate_price="",
                              **{"variation_attr": [self.colour.pk]})
        self.assertContains(r, "enter the price for the new variations")
        self.assertFalse(Product.objects.exists())

    def test_attribute_not_used_for_variations_is_product_information(self):
        purity = Attribute.objects.create(name="Gold Purity", display=Attribute.Display.BUTTONS)
        k18 = purity.values.create(value="18K")
        self.post_product(variation_values=[self.golds[0].pk, self.golds[1].pk, k18.pk],
                          variation_attr=[self.colour.pk], generate_variations="1", generate_price="900")
        product = Product.objects.get(sku="SSRG002")
        self.assertEqual(product.variations.count(), 2)  # purity didn't multiply the variations
        self.assertEqual(list(product.variation_attributes.values_list("name", flat=True)), ["Metal Colour"])
        self.client.logout()
        page = self.client.get(product.get_absolute_url())
        self.assertContains(page, "<dt>Gold Purity</dt><dd>18K</dd>", html=False)

    def test_save_as_draft_hides_the_product(self):
        self.post_product(product_type="simple", regular_price="900", save_draft="1")
        self.assertFalse(Product.objects.get(sku="SSRG002").is_active)

    def test_tags_and_brand_are_saved_and_searchable(self):
        self.post_product(product_type="simple", regular_price="900", brand="H Diamond", tags_text="pear, side stone")
        product = Product.objects.get(sku="SSRG002")
        self.assertEqual(sorted(product.tags.values_list("name", flat=True)), ["pear", "side stone"])
        self.assertContains(self.client.get(reverse("dashboard:product_list") + "?q=side+stone"), "SSRG002")
        self.assertContains(self.client.get(reverse("dashboard:product_list") + "?type=simple"), "SSRG002")


class VariationEditingTests(Base):
    def setUp(self):
        super().setUp()
        self.post_product(variation_values=[self.golds[0].pk, self.golds[1].pk], generate_variations="1",
                          generate_price="1000")
        self.product = Product.objects.get(sku="SSRG002")
        self.rose = self.product.variations.get(attribute_values=self.golds[1])

    def edit_rows(self, row_changes=None):
        row_changes = row_changes or {}
        data = dict(FORMSETS, name=self.product.name, sku=self.product.sku, category=self.category.pk,
                    product_type="variable", price_prefix="from", metal_type="18k_gold", stock_quantity="0",
                    is_active="on", variation_values=[self.golds[0].pk, self.golds[1].pk])
        rows = list(self.product.variations.order_by("pk"))
        data.update({"variations-TOTAL_FORMS": str(len(rows)), "variations-INITIAL_FORMS": str(len(rows))})
        for i, v in enumerate(rows):
            row = {"id": v.pk, f"attr_{self.colour.pk}": v.attribute_values.first().pk, "sku": v.sku,
                   "regular_price": str(v.regular_price), "stock_quantity": "0", "availability": v.availability,
                   "is_active": "on", "sort_order": str(i), "name": "", "description": ""}
            row.update(row_changes.get(v.pk, {}))
            data.update({f"variations-{i}-{k}": val for k, val in row.items()})
        return self.client.post(reverse("dashboard:product_edit", args=[self.product.pk]), data)

    def test_variation_gallery_upload_and_delete(self):
        self.edit_rows({self.rose.pk: {"gallery_upload": [jpg("rose1.jpg"), jpg("rose2.jpg")], "name": "Rose Gold"}})
        self.assertEqual(self.rose.gallery_images.count(), 2)
        self.rose.refresh_from_db()
        self.assertEqual(self.rose.display_name, "Rose Gold")
        first = self.rose.gallery_images.first()
        # tick “Delete” on one photo
        r = self.client.post(reverse("dashboard:product_edit", args=[self.product.pk]),
                             {**self._last_data(), "delete_variation_image": [first.pk]})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(VariationImage.objects.filter(pk=first.pk).exists())
        self.assertEqual(self.rose.gallery_images.count(), 1)

    def _last_data(self):
        data = dict(FORMSETS, name=self.product.name, sku=self.product.sku, category=self.category.pk,
                    product_type="variable", price_prefix="from", metal_type="18k_gold", stock_quantity="0",
                    is_active="on", variation_values=[self.golds[0].pk, self.golds[1].pk])
        rows = list(self.product.variations.order_by("pk"))
        data.update({"variations-TOTAL_FORMS": str(len(rows)), "variations-INITIAL_FORMS": str(len(rows))})
        for i, v in enumerate(rows):
            data.update({f"variations-{i}-{k}": val for k, val in {
                "id": v.pk, f"attr_{self.colour.pk}": v.attribute_values.first().pk, "sku": v.sku,
                "regular_price": str(v.regular_price), "stock_quantity": "0", "availability": v.availability,
                "is_active": "on", "sort_order": str(i)}.items()})
        return data

    def test_colour_photos_switch_on_the_product_page(self):
        self.edit_rows({self.rose.pk: {"gallery_upload": [jpg("rose1.jpg")]}})
        self.client.logout()
        r = self.client.get(self.product.get_absolute_url())
        media = json.loads(json.dumps(r.context["media"]))
        rose_photos = media["colours"][self.golds[1].value.lower()]
        self.assertIn("rose1", rose_photos[0]["src"])
        self.assertIn(str(self.rose.pk), media["variations"])
        self.assertNotIn(self.golds[0].value.lower(), media["colours"])  # yellow has no own photos: product gallery

    def test_sale_dates_control_the_price(self):
        now = timezone.now()
        ProductVariation.objects.filter(pk=self.rose.pk).update(sale_price=800, sale_start=now + timedelta(days=2))
        self.rose.refresh_from_db()
        self.assertEqual(self.rose.current_price, Decimal("1000"))  # sale hasn't started
        ProductVariation.objects.filter(pk=self.rose.pk).update(sale_start=now - timedelta(days=1),
                                                                sale_end=now + timedelta(days=1))
        self.rose.refresh_from_db()
        self.assertEqual(self.rose.current_price, Decimal("800"))
        ProductVariation.objects.filter(pk=self.rose.pk).update(sale_end=now - timedelta(hours=1))
        self.rose.refresh_from_db()
        self.assertEqual(self.rose.current_price, Decimal("1000"))  # sale ended

    def test_duplicate_copies_everything_as_a_hidden_product(self):
        ProductImage.objects.create(product=self.product, image=jpg("gallery.jpg"))
        VariationImage.objects.create(variation=self.rose, image=jpg("rose.jpg"))
        r = self.client.post(reverse("dashboard:product_duplicate", args=[self.product.pk]))
        copy = Product.objects.exclude(pk=self.product.pk).get()
        self.assertRedirects(r, reverse("dashboard:product_edit", args=[copy.pk]), fetch_redirect_response=False)
        self.assertFalse(copy.is_active)
        self.assertEqual((copy.sku, copy.variations.count(), copy.images.count()), ("SSRG002-COPY", 2, 1))
        self.assertNotEqual(copy.images.get().image.name, self.product.images.get().image.name)  # its own file
        self.assertEqual(VariationImage.objects.filter(variation__product=copy).count(), 1)
        self.assertEqual(set(copy.variation_values.all()), set(self.product.variation_values.all()))


class StoneAndBagTests(Base):
    def setUp(self):
        super().setUp()
        self.product = Product.objects.create(name="Amara", sku="AMARA", category=self.category,
                                              regular_price=Decimal("1200"), made_to_order=True)
        self.stone = StoneOption.objects.create(name="1.00 ct Lab-grown Oval", price=Decimal("850"))
        self.other = StoneOption.objects.create(name="2.00 ct Natural Round", price=Decimal("9000"))
        self.product.stone_options.add(self.stone)
        self.client.logout()

    def test_stone_is_added_to_the_price_bag_and_order(self):
        page = self.client.get(self.product.get_absolute_url())
        self.assertContains(page, "1.00 ct Lab-grown Oval")
        self.assertContains(page, "Choose your stone")
        self.assertNotContains(page, "2.00 ct Natural Round")  # not offered with this ring
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"stone": self.stone.pk, "quantity": 1})
        bag = self.client.get(reverse("cart:detail"))
        self.assertContains(bag, "Stone: 1.00 ct Lab-grown Oval")
        self.assertContains(bag, "2,050")
        self.client.post(reverse("orders:checkout"), CHECKOUT)
        item = Order.objects.get().items.get()
        self.assertEqual((item.stone, item.stone_price, item.unit_price),
                         ("1.00 ct Lab-grown Oval", Decimal("850.00"), Decimal("2050.00")))

    def test_stone_not_offered_is_refused(self):
        r = self.client.post(reverse("cart:add", args=[self.product.pk]), {"stone": self.other.pk, "quantity": 1},
                             follow=True)
        self.assertContains(r, "That stone is not available for this ring.")
        self.assertNotContains(self.client.get(reverse("cart:detail")), "Natural Round")

    def test_variation_quantity_is_checked_against_stock(self):
        p = Product.objects.create(name="Var", sku="VAR1", category=self.category, regular_price=1,
                                   product_type=Product.ProductType.VARIABLE)
        v = ProductVariation.objects.create(product=p, sku="VAR1-A", regular_price=500, stock_quantity=1)
        v.attribute_values.add(Attribute.objects.get(name="Metal Colour").values.first())
        p.variation_attributes.add(Attribute.objects.get(name="Metal Colour"))
        r = self.client.post(reverse("cart:add", args=[p.pk]), {"variation": v.pk, "quantity": 2}, follow=True)
        self.assertContains(r, "only 1 of this option are available")


class ProductPageAndHomepageTests(Base):
    def setUp(self):
        super().setUp()
        self.product = Product.objects.create(name="Amara", sku="AMARA", category=self.category,
                                              regular_price=Decimal("1200"), made_to_order=True,
                                              details="Band width 2 mm.")
        self.rose = MetalColour.objects.get(name="18K Rose Gold")
        self.yellow = MetalColour.objects.get(name="18K Yellow Gold")
        self.product.metal_colours.add(self.rose, self.yellow)
        ProductImage.objects.create(product=self.product, image=jpg("rose.jpg"), metal_colour=self.rose)
        ProductImage.objects.create(product=self.product, image=jpg("yellow.jpg"), metal_colour=self.yellow)

    def test_product_page_buttons_and_information_come_from_settings(self):
        SiteSettings.objects.update(whatsapp_number="+44 7000 111222", call_button_text="Ring us",
                                    shipping_info="Insured UK delivery.")
        self.client.logout()
        r = self.client.get(self.product.get_absolute_url())
        self.assertContains(r, "https://wa.me/447000111222?text=Hello%2C%20I%27m%20interested%20in%20Amara")
        self.assertContains(r, "Ring us")
        self.assertContains(r, "Insured UK delivery.")
        self.assertContains(r, "Band width 2 mm.")
        self.assertContains(r, "Returns policy")
        self.assertContains(r, reverse("appointments:book") + "?product=AMARA")
        self.assertContains(self.client.get(reverse("appointments:book") + "?product=AMARA"), "I&#x27;d like to see: Amara")

    def test_product_page_settings_screen_saves(self):
        r = self.client.get(reverse("dashboard:product_page_settings"))
        self.assertContains(r, 'name="whatsapp_number"')
        data = {f: getattr(SiteSettings.load(), f) for f in [
            "add_to_bag_text", "choose_stone_text", "appointment_button_text", "call_button_text", "whatsapp_button_text",
            "wishlist_button_text", "whatsapp_number", "whatsapp_message", "size_guide_text", "size_guide_link_text",
            "size_guide_url", "shipping_info", "returns_info"]}
        data["add_to_bag_text"] = "Add to basket"
        self.assertEqual(self.client.post(reverse("dashboard:product_page_settings"), data).status_code, 302)
        self.assertEqual(SiteSettings.load().add_to_bag_text, "Add to basket")

    def test_homepage_card_dots_carry_each_colours_photo(self):
        HomeProductCard.objects.create(section="favourites", product=self.product, sort_order=0)
        self.client.logout()
        page = self.client.get("/")
        html = page.content.decode()
        rose_url = self.product.images.get(metal_colour=self.rose).image.url
        self.assertIn('data-colour="18k-rose-gold"', html)
        self.assertEqual(page.context["card_media"][str(self.product.pk)]["18k-rose-gold"][0]["src"], rose_url)
        self.assertIn('class="card-extras"', html)

    def test_quick_add_for_simple_products_without_choices(self):
        HomeProductCard.objects.create(section="favourites", product=self.product, sort_order=0)
        self.client.logout()
        html = self.client.get("/").content.decode()
        self.assertIn("Quick add", html)
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"quantity": 1, "colour": self.yellow.pk})
        bag = self.client.get(reverse("cart:detail"))
        self.assertEqual(len(bag.context["cart"]), 1)
        self.assertContains(bag, "18K Yellow Gold")

    def test_homepage_rows_use_limit_and_category(self):
        HomeProductCard.objects.all().delete()
        other = Category.objects.create(name="Wedding bands test")
        band = Product.objects.create(name="Plain band", sku="BAND", category=other, regular_price=300)
        HomePage.objects.update(favourites_category=other, favourites_limit=1)
        html = self.client.get("/").content.decode()
        self.assertIn(band.get_absolute_url(), html)
        self.assertEqual(html.count('class="product" data-card'), 1)
