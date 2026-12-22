from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.orders.models import Coupon, Order
from apps.products.models import RingSize
from apps.products.tests.helpers import MediaTestMixin, make_catalogue
from apps.website.models import SiteSettings

User = get_user_model()
CHECKOUT = {"full_name": "Sam Doe", "email": "sam@test.com", "phone": "0770", "line1": "1 Street", "city": "London",
            "postcode": "EC1N 8DL", "country": "United Kingdom", "payment_method": "cod", "billing_same_as_shipping": "on"}


class CartCheckoutTests(MediaTestMixin, TestCase):
    def setUp(self):
        self.cat, self.yellow, self.rose, self.product = make_catalogue()
        self.size = RingSize.objects.create(name="L")
        self.product.ring_sizes.add(self.size)

    def add(self, qty=1, **extra):
        data = {"colour": self.yellow.pk, "size": self.size.pk, "quantity": qty, **extra}
        return self.client.post(reverse("cart:add", args=[self.product.pk]), data)

    def test_add_requires_size_when_product_has_sizes(self):
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"colour": self.yellow.pk, "quantity": 1})
        self.assertNotContains(self.client.get(reverse("cart:detail")), "Amelina")

    def test_cart_flow_and_header_count(self):
        self.add(2)
        r = self.client.get(reverse("cart:detail"))
        self.assertContains(r, "Amelina Solitaire Engagement Ring")
        self.assertContains(r, "£2,390.00")
        self.assertContains(r, "bag (2)")
        key = r.context["cart"].lines[0].key
        self.client.post(reverse("cart:update"), {"key": key, "quantity": 1})
        self.assertContains(self.client.get(reverse("cart:detail")), "bag (1)")
        self.client.post(reverse("cart:remove"), {"key": key})
        self.assertContains(self.client.get(reverse("cart:detail")), "Your bag is empty")

    def test_price_comes_from_database_not_session(self):
        self.add()
        self.product.regular_price = Decimal("999")
        self.product.save()
        self.assertContains(self.client.get(reverse("cart:detail")), "£999.00")

    def test_checkout_creates_order_reduces_stock_and_emails(self):
        self.add(3)
        r = self.client.post(reverse("orders:checkout"), CHECKOUT)
        order = Order.objects.get()
        self.assertRedirects(r, reverse("orders:confirmation", args=[order.number]))
        self.assertEqual(order.total, Decimal("3585.00"))
        self.assertEqual(order.items.get().ring_size, "L")
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 1)
        self.assertEqual(order.payments.get().status, "pending")
        self.assertEqual([m.to for m in mail.outbox], [["sam@test.com"], ["info@hdiamondjewellery.co.uk"]])  # customer, staff
        self.assertContains(self.client.get(r.url), order.number)
        pdf = self.client.get(reverse("orders:invoice", args=[order.number]))
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(self.client.get(reverse("cart:detail")).context["cart"].lines, [])

    def test_cannot_buy_more_than_stock(self):
        self.add(5)  # only 4 in stock: refused when adding (V9), so it never reaches the bag
        page = self.client.get(reverse("cart:detail"))
        self.assertContains(page, "only 4 ×")
        self.assertContains(page, "Your bag is empty")
        self.client.post(reverse("orders:checkout"), CHECKOUT)
        self.assertFalse(Order.objects.exists())

    def test_other_people_cannot_see_an_order(self):
        self.add()
        self.client.post(reverse("orders:checkout"), CHECKOUT)
        order = Order.objects.get()
        self.client.logout()
        self.client.cookies.clear()
        self.assertEqual(self.client.get(reverse("orders:confirmation", args=[order.number])).status_code, 404)
        self.assertEqual(self.client.get(reverse("orders:invoice", args=[order.number])).status_code, 404)

    def test_coupon_box_hidden_by_default(self):
        Coupon.objects.create(code="TEN", kind="percent", value=10)
        self.add()
        self.assertNotContains(self.client.get(reverse("cart:detail")), "Coupon code")
        self.assertNotContains(self.client.get(reverse("orders:checkout")), "Have a coupon?")
        r = self.client.post(reverse("cart:coupon_apply"), {"code": "ten"}, follow=True)
        self.assertContains(r, "not available")
        self.assertIsNone(r.context["cart"].coupon)

    def test_coupon_rules(self):
        s = SiteSettings.load()
        s.show_coupon_field = True
        s.save()
        Coupon.objects.create(code="TEN", kind="percent", value=10)
        Coupon.objects.create(code="OLD", kind="fixed", value=50, valid_until=timezone.now() - timedelta(days=1))
        Coupon.objects.create(code="BIG", kind="fixed", value=50, minimum_order=5000)
        self.add()
        for code, msg in [("nope", "doesn"), ("old", "expired"), ("big", "minimum order")]:
            r = self.client.post(reverse("cart:coupon_apply"), {"code": code}, follow=True)
            self.assertContains(r, msg)
        r = self.client.post(reverse("cart:coupon_apply"), {"code": "ten"}, follow=True)
        self.assertContains(r, "−£119.50")
        self.client.post(reverse("orders:checkout"), CHECKOUT)
        order = Order.objects.get()
        self.assertEqual(order.discount, Decimal("119.50"))
        self.assertEqual(order.total, Decimal("1075.50"))
        self.assertEqual(Coupon.objects.get(code="TEN").used_count, 1)

    def test_shipping_fee_and_free_threshold(self):
        s = SiteSettings.load()
        s.shipping_fee, s.free_shipping_over = Decimal("15"), Decimal("2000")
        s.save()
        self.add()
        self.assertEqual(self.client.get(reverse("cart:detail")).context["cart"].shipping, Decimal("15"))
        self.add()
        self.assertEqual(self.client.get(reverse("cart:detail")).context["cart"].shipping, Decimal("0"))

    def test_logged_in_checkout_saves_address_and_shows_in_account(self):
        user = User.objects.create_user("a@test.com", "a@test.com", "x-Pass-12345")
        self.client.force_login(user)
        self.add()
        self.client.post(reverse("orders:checkout"), {**CHECKOUT, "save_address": "on"})
        order = Order.objects.get()
        self.assertEqual(order.user, user)
        self.assertEqual(user.addresses.count(), 1)
        self.assertContains(self.client.get(reverse("customers:orders")), order.number)
        self.assertContains(self.client.get(reverse("customers:order_detail", args=[order.number])), "Download invoice")
