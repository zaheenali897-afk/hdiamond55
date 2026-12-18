"""V9: WooCommerce-style colour variations from admin to order.

The acceptance case from the brief: the admin makes a ring with Rose Gold and White Gold variations, each with its
own photo and gallery; the customer picks a colour and gets that colour's photos, price, SKU and stock; the bag and
the order keep the exact variation. Plus the root causes fixed in V9.
"""
import io
import json
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.orders.models import Order
from apps.products.models import (
    Attribute, AttributeValue, Category, MetalColour, Product, ProductImage, ProductVariation, Review, RingSize,
)
from apps.products.tests.helpers import MediaTestMixin, make_image
from apps.products.variation_attributes import ensure_variation_attributes

User = get_user_model()
FORMSETS = {"images-TOTAL_FORMS": "0", "images-INITIAL_FORMS": "0", "images-MIN_NUM_FORMS": "0",
            "images-MAX_NUM_FORMS": "1000", "variations-TOTAL_FORMS": "0", "variations-INITIAL_FORMS": "0",
            "variations-MIN_NUM_FORMS": "0", "variations-MAX_NUM_FORMS": "1000"}
CHECKOUT = {"full_name": "Sam Doe", "email": "sam@test.com", "phone": "0770", "line1": "1 Street", "city": "London",
            "postcode": "EC1N 8DL", "country": "United Kingdom", "payment_method": "cod",
            "billing_same_as_shipping": "on"}


class MissingAttributesTests(TestCase):
    """Root cause: "Metal Colour" was never created when "Diamond Shape" already existed."""

    def setUp(self):
        shape = Attribute.objects.create(name="Diamond Shape", display="buttons", is_diamond_shape=True)
        AttributeValue.objects.create(attribute=shape, value="Oval")
        MetalColour.objects.create(name="18K Rose Gold", hex_code="#E0A899", sort_order=1)
        MetalColour.objects.create(name="18K White Gold", hex_code="#D9D9D9", sort_order=2)
        RingSize.objects.create(name="K", sort_order=1)

    def test_colour_and_size_attributes_are_added_next_to_diamond_shape(self):
        created = ensure_variation_attributes(Attribute, AttributeValue, MetalColour, RingSize)
        self.assertEqual(created, ["Metal Colour", "Ring Size"])
        colour = Attribute.objects.get(name="Metal Colour")
        self.assertEqual(colour.display, "swatches")
        self.assertEqual([(v.value, v.colour) for v in colour.values.all()],
                         [("18K Rose Gold", "#E0A899"), ("18K White Gold", "#D9D9D9")])
        self.assertTrue(Attribute.objects.filter(name="Diamond Shape").exists())  # untouched

    def test_running_again_changes_nothing(self):
        ensure_variation_attributes(Attribute, AttributeValue, MetalColour, RingSize)
        Attribute.objects.get(name="Metal Colour").values.filter(value="18K White Gold").update(colour="#FFFFFF")
        self.assertEqual(ensure_variation_attributes(Attribute, AttributeValue, MetalColour, RingSize), [])
        self.assertEqual(Attribute.objects.filter(name="Metal Colour").count(), 1)
        self.assertTrue(AttributeValue.objects.filter(value="18K White Gold", colour="#FFFFFF").exists())

    def test_an_existing_swatch_attribute_is_respected(self):
        Attribute.objects.create(name="Gold Colour", display="swatches")
        self.assertEqual(ensure_variation_attributes(Attribute, AttributeValue, MetalColour, RingSize), ["Ring Size"])


class Base(MediaTestMixin, TestCase):
    def setUp(self):
        call_command("setup_site", "--no-products", stdout=io.StringIO())
        self.owner = User.objects.create_superuser("o@test.com", "o@test.com", "Owner-Pass-12345")
        self.client.force_login(self.owner)
        self.category = Category.objects.first()
        self.colour = Attribute.objects.get(name="Metal Colour")
        self.golds = {v.value: v for v in self.colour.values.all()}
        self.rose_value = self.golds["18K Rose Gold"]
        self.white_value = self.golds["18K White Gold"]

    def product_data(self, **extra):
        data = dict(FORMSETS, name="Diamond Engagement Ring", sku="DER1", category=self.category.pk,
                    product_type="variable", price_prefix="from", metal_type="18k_gold", delivery_time="3–4 weeks",
                    stock_quantity="0", is_active="on", variation_attr=[self.colour.pk],
                    variation_values=[self.rose_value.pk, self.white_value.pk])
        data.update(extra)
        return data

    def make_rose_and_white(self):
        """Admin: create the product, generate the two variations, then give each its price, stock and photos."""
        existing = Product.objects.filter(sku="DER1").first()
        url = reverse("dashboard:product_edit", args=[existing.pk]) if existing else reverse("dashboard:product_add")
        self.client.post(url, self.product_data(generate_variations="1", generate_price="1000"))
        product = Product.objects.get(sku="DER1")
        rose = product.variations.get(attribute_values=self.rose_value)
        white = product.variations.get(attribute_values=self.white_value)
        changes = {
            rose.pk: {"regular_price": "1200", "stock_quantity": "2", "availability": "stock",
                      "image": make_image("rose-main.jpg", (220, 150, 140)),
                      "gallery_upload": [make_image("rose-g1.jpg"), make_image("rose-g2.jpg")]},
            white.pk: {"regular_price": "1500", "sale_price": "1400", "stock_quantity": "1", "availability": "stock",
                       "image": make_image("white-main.jpg", (230, 230, 230)),
                       "gallery_upload": [make_image("white-g1.jpg")]},
        }
        rows = list(product.variations.order_by("pk"))
        data = self.product_data(publish="1")
        data.update({"variations-TOTAL_FORMS": str(len(rows)), "variations-INITIAL_FORMS": str(len(rows))})
        for i, v in enumerate(rows):
            row = {"id": v.pk, f"attr_{self.colour.pk}": v.attribute_values.first().pk, "sku": v.sku,
                   "regular_price": str(v.regular_price), "stock_quantity": "0", "availability": v.availability,
                   "is_active": "on", "sort_order": str(i), "name": "", "description": ""}
            row.update(changes.get(v.pk, {}))
            data.update({f"variations-{i}-{k}": val for k, val in row.items()})
        response = self.client.post(reverse("dashboard:product_edit", args=[product.pk]), data)
        self.assertEqual(response.status_code, 302, getattr(response, "context", None) and response.context.get("form").errors)
        rose.refresh_from_db()
        white.refresh_from_db()
        product.refresh_from_db()
        return product, rose, white

    def page_json(self, response, element_id):
        html = response.content.decode()
        start = html.index(f'id="{element_id}"')
        start = html.index(">", start) + 1
        return json.loads(html[start:html.index("</script>", start)])


class AdminPublishTests(Base):
    def test_variable_product_without_variations_stays_draft_with_an_error(self):
        response = self.client.post(reverse("dashboard:product_add"), self.product_data(publish="1"), follow=True)
        product = Product.objects.get(sku="DER1")
        self.assertFalse(product.is_active)
        self.assertContains(response, "needs at least one enabled variation")
        self.client.logout()
        self.assertEqual(self.client.get(product.get_absolute_url()).status_code, 404)

    def test_bulk_publish_skips_variable_products_without_variations(self):
        self.client.post(reverse("dashboard:product_add"), self.product_data(save_draft="1"))
        product = Product.objects.get(sku="DER1")
        r = self.client.post(reverse("dashboard:product_bulk"), {"ids": [product.pk], "action": "publish"}, follow=True)
        product.refresh_from_db()
        self.assertFalse(product.is_active)
        self.assertContains(r, "Not published")

    def test_with_variations_it_is_published(self):
        product, rose, white = self.make_rose_and_white()
        self.assertTrue(product.is_active)
        self.assertEqual((rose.regular_price, rose.stock_quantity), (Decimal("1200"), 2))
        self.assertTrue(rose.image.name.endswith(".jpg"))
        self.assertEqual(rose.gallery_images.count(), 2)
        self.assertEqual(white.gallery_images.count(), 1)
        self.assertEqual(product.regular_price, Decimal("1200"))  # "from" price = cheapest variation

    def test_shop_shows_the_product_only_once_it_has_variations(self):
        self.client.post(reverse("dashboard:product_add"), self.product_data(publish="1"))
        self.client.logout()
        self.assertNotContains(self.client.get(reverse("products:shop")), "Diamond Engagement Ring")
        self.client.force_login(self.owner)
        self.make_rose_and_white()
        self.client.logout()
        self.assertContains(self.client.get(reverse("products:shop")), "Diamond Engagement Ring")

    def test_customers_cannot_open_the_product_editor(self):
        product, _, _ = self.make_rose_and_white()
        self.client.logout()
        customer = User.objects.create_user("c@test.com", "c@test.com", "Customer-Pass-1")
        self.client.force_login(customer)
        r = self.client.get(reverse("dashboard:product_edit", args=[product.pk]))
        self.assertNotEqual(r.status_code, 200)
        r = self.client.post(reverse("dashboard:product_edit", args=[product.pk]), self.product_data(name="Hacked"))
        product.refresh_from_db()
        self.assertEqual(product.name, "Diamond Engagement Ring")


class ProductPageTests(Base):
    def test_each_colour_has_its_own_photos_price_and_stock(self):
        product, rose, white = self.make_rose_and_white()
        self.client.logout()
        page = self.client.get(product.get_absolute_url())
        media = self.page_json(page, "pdp-media")
        data = {v["id"]: v for v in self.page_json(page, "variation-data")}
        rose_srcs = [p["src"] for p in media["variations"][str(rose.pk)]]
        white_srcs = [p["src"] for p in media["variations"][str(white.pk)]]
        self.assertEqual(len(rose_srcs), 3)  # primary + 2 gallery photos, primary first
        self.assertIn("rose-main", rose_srcs[0])
        self.assertEqual(len(white_srcs), 2)
        self.assertIn("white-main", white_srcs[0])
        self.assertFalse(set(rose_srcs) & set(white_srcs))  # never another colour's photos
        self.assertEqual(media["colours"]["18k rose gold"][0]["src"], rose_srcs[0])
        self.assertEqual((data[rose.pk]["amount"], data[rose.pk]["sku"], data[rose.pk]["stock"]), (1200.0, rose.sku, 2))
        self.assertEqual((data[white.pk]["amount"], data[white.pk]["regular_amount"], data[white.pk]["on_sale"]),
                         (1400.0, 1500.0, True))
        # swatches come from the database, with their colours
        self.assertContains(page, 'data-name="18K Rose Gold"')
        self.assertContains(page, 'data-name="18K White Gold"')

    def test_first_swatch_is_selected_and_its_photos_shown(self):
        product, rose, white = self.make_rose_and_white()
        self.client.logout()
        page = self.client.get(product.get_absolute_url())
        first_value = page.context["variation_attributes"][0]["values"][0]
        self.assertIn(first_value.pk, page.context["preselected"])
        shown = [p["src"] for p in page.context["initial_gallery"]]
        expected = rose if first_value == self.rose_value else white
        self.assertEqual(shown, [p["src"] for p in page.context["media"]["variations"][expected.pk]])

    def test_colour_without_photos_falls_back_to_parent_photos_not_another_colour(self):
        product, rose, white = self.make_rose_and_white()
        white.image.delete(save=True)
        for photo in white.gallery_images.all():
            photo.delete()
        ProductImage.objects.create(product=product, image=make_image("parent.jpg"))  # shared, untagged
        self.client.logout()
        media = self.page_json(self.client.get(product.get_absolute_url()), "pdp-media")
        self.assertNotIn(str(white.pk), media["variations"])
        self.assertNotIn("18k white gold", media["colours"])  # JS then uses media.shared
        shared = [p["src"] for p in media["shared"]]
        self.assertTrue(any("parent" in s for s in shared))
        self.assertFalse(any("rose" in s for s in shared))

    def test_simple_product_main_image_is_shown_with_its_gallery(self):
        product = Product.objects.create(name="Plain Band", sku="BAND1", category=self.category,
                                         regular_price=Decimal("300"), stock_quantity=3,
                                         main_image=make_image("band-main.jpg"))
        ProductImage.objects.create(product=product, image=make_image("band-side.jpg"))
        self.client.logout()
        shown = [p["src"] for p in self.client.get(product.get_absolute_url()).context["initial_gallery"]]
        self.assertEqual(len(shown), 2)
        self.assertIn("band-main", shown[0])  # before V9 the main image was left out of the product page


class CartAndCheckoutTests(Base):
    def setUp(self):
        super().setUp()
        self.product, self.rose, self.white = self.make_rose_and_white()
        self.client.logout()

    def add(self, variation, qty=1, **extra):
        return self.client.post(reverse("cart:add", args=[self.product.pk]),
                                {"variation": variation.pk, "quantity": qty, **extra})

    def test_two_colours_are_two_separate_bag_lines(self):
        self.add(self.rose)
        self.add(self.white)
        lines = self.client.get(reverse("cart:detail")).context["cart"].lines
        self.assertEqual(len(lines), 2)
        by_variation = {l.variation.pk: l for l in lines}
        self.assertEqual(by_variation[self.rose.pk].unit_price, Decimal("1200"))
        self.assertEqual(by_variation[self.white.pk].unit_price, Decimal("1400"))
        self.assertEqual(by_variation[self.rose.pk].sku, self.rose.sku)
        self.assertIn("rose-main", by_variation[self.rose.pk].image.name)
        self.assertIn("white-main", by_variation[self.white.pk].image.name)
        self.assertIn("18K Rose Gold", by_variation[self.rose.pk].options)

    def test_attribute_choice_without_javascript_finds_the_variation(self):
        self.client.post(reverse("cart:add", args=[self.product.pk]),
                         {f"attr_{self.colour.slug}": self.white_value.pk, "quantity": 1})
        lines = self.client.get(reverse("cart:detail")).context["cart"].lines
        self.assertEqual([l.variation.pk for l in lines], [self.white.pk])

    def test_parent_product_alone_cannot_be_bought(self):
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"quantity": 1})
        self.assertEqual(len(self.client.get(reverse("cart:detail")).context["cart"].lines), 0)

    def test_variation_of_another_product_is_refused(self):
        other = Product.objects.create(name="Other", sku="OTH1", category=self.category,
                                       regular_price=Decimal("10"), product_type="variable")
        foreign = ProductVariation.objects.create(product=other, sku="OTH1-A", regular_price=Decimal("1"),
                                                  stock_quantity=5)
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"variation": foreign.pk, "quantity": 1})
        self.assertEqual(len(self.client.get(reverse("cart:detail")).context["cart"].lines), 0)

    def test_price_sent_by_the_browser_is_ignored(self):
        self.add(self.rose, price="1", amount="1", unit_price="1")
        line = self.client.get(reverse("cart:detail")).context["cart"].lines[0]
        self.assertEqual(line.unit_price, Decimal("1200"))

    def test_cannot_add_more_than_stock_in_several_steps(self):
        self.add(self.rose, 2)  # rose stock = 2
        self.add(self.rose, 1)
        page = self.client.get(reverse("cart:detail"))
        self.assertContains(page, "you already have 2 in your bag")
        self.assertEqual(sum(l.quantity for l in page.context["cart"].lines), 2)

    def test_quantity_update_is_capped_at_stock(self):
        self.add(self.rose, 1)
        key = self.client.get(reverse("cart:detail")).context["cart"].lines[0].key
        self.client.post(reverse("cart:update"), {"key": key, "quantity": 5})
        page = self.client.get(reverse("cart:detail"))
        self.assertEqual(page.context["cart"].lines[0].quantity, 2)
        self.assertContains(page, "quantity set to 2")

    def test_out_of_stock_variation_cannot_be_added(self):
        ProductVariation.objects.filter(pk=self.white.pk).update(stock_quantity=0)
        self.add(self.white)
        self.assertEqual(len(self.client.get(reverse("cart:detail")).context["cart"].lines), 0)

    def test_variation_switched_off_after_adding_is_removed_from_the_bag(self):
        self.add(self.white)
        ProductVariation.objects.filter(pk=self.white.pk).update(is_active=False)
        self.assertEqual(len(self.client.get(reverse("cart:detail")).context["cart"].lines), 0)

    def test_order_keeps_each_variation_its_price_photo_and_reduces_its_stock(self):
        self.add(self.rose, 2)
        self.add(self.white, 1)
        self.client.post(reverse("orders:checkout"), CHECKOUT)
        order = Order.objects.get()
        items = {i.variation_id: i for i in order.items.all()}
        self.assertEqual(len(items), 2)
        rose_item, white_item = items[self.rose.pk], items[self.white.pk]
        self.assertEqual((rose_item.sku, rose_item.unit_price, rose_item.quantity), (self.rose.sku, Decimal("1200"), 2))
        self.assertEqual((white_item.sku, white_item.unit_price), (self.white.sku, Decimal("1400")))
        self.assertIn("18K Rose Gold", rose_item.variation_label)
        self.assertIn("rose-main", rose_item.image)
        self.assertIn("white-main", white_item.image_url)
        self.rose.refresh_from_db()
        self.white.refresh_from_db()
        self.assertEqual((self.rose.stock_quantity, self.white.stock_quantity), (0, 0))
        # price changes later do not touch the order
        ProductVariation.objects.filter(pk=self.rose.pk).update(regular_price=Decimal("9999"))
        rose_item.refresh_from_db()
        self.assertEqual(rose_item.unit_price, Decimal("1200"))

    def test_checkout_refuses_when_stock_ran_out_meanwhile(self):
        self.add(self.rose, 2)
        ProductVariation.objects.filter(pk=self.rose.pk).update(stock_quantity=1)
        self.client.post(reverse("orders:checkout"), CHECKOUT)
        self.assertFalse(Order.objects.exists())
        self.rose.refresh_from_db()
        self.assertEqual(self.rose.stock_quantity, 1)

    def test_editing_variations_keeps_reviews(self):
        review = Review.objects.create(product=self.product, name="Ana", rating=5, title="Lovely",
                                       body="Beautiful ring, thank you.", status=Review.Status.APPROVED)
        self.client.force_login(self.owner)
        self.client.post(reverse("dashboard:variation_toggle", args=[self.product.pk, self.white.pk]))
        self.assertTrue(Review.objects.filter(pk=review.pk, product=self.product).exists())
