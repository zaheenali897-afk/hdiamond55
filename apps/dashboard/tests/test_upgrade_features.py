import unittest
"""Tests for the V2 upgrade: data control, variations, reviews, orders/refunds, customers, passwords,
homepage builder, page texts, custom CSS, dashboard theme, contact form and billing address."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core import mail
from django.core.management import call_command
from django.db import connection
from django.test import TestCase

SQLITE_ONLY = unittest.skipUnless(connection.vendor == "sqlite", "This command's database-file copy/import is for SQLite only")
from django.urls import reverse

from apps.dashboard.tests.helpers import shop_staff
from apps.orders.models import Order, OrderNote, Payment
from apps.products.models import Attribute, AttributeValue, Category, Product, ProductVariation, Review
from apps.products.tests.helpers import MediaTestMixin, make_catalogue
from apps.website.models import ContactMessage, CustomStyle, CustomStyleRevision, HomeSection, NavLink, Page, SystemPage
from apps.dashboard.models import DashboardTheme

User = get_user_model()
CHECKOUT = {"full_name": "Sam Doe", "email": "sam@test.com", "phone": "0770", "line1": "1 Street", "city": "London",
            "postcode": "EC1N 8DL", "country": "United Kingdom", "payment_method": "cod", "billing_same_as_shipping": "on"}


def grant(user, *codenames):
    for code in codenames:
        user.user_permissions.add(Permission.objects.get(codename=code))
    return User.objects.get(pk=user.pk)  # clear the permission cache


# ---------------------------------------------------------------------------
# Strict data control
# ---------------------------------------------------------------------------
class DataControlTests(TestCase):
    def test_setup_site_never_creates_business_data(self):
        call_command("setup_site", verbosity=0)
        call_command("setup_site", verbosity=0)  # running twice must not duplicate anything
        self.assertEqual(User.objects.count(), 0)
        # The only products are the two from the owner's original HTML (authorised import), each exactly once.
        self.assertEqual(sorted(Product.objects.values_list("sku", flat=True)), ["005-ROUND", "HD-VALERIA-OVAL-SOLITAIRE"])
        self.assertTrue(all(p.original_import for p in Product.objects.all()))
        self.assertEqual(ProductVariation.objects.count(), 0)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(Review.objects.count(), 0)
        self.assertEqual(ContactMessage.objects.count(), 0)
        self.assertEqual(NavLink.objects.filter(location="header", label="Home").count(), 1)

    def test_purge_is_dry_run_by_default(self):
        demo = User.objects.create_user("sarah.ahmed@example.com", "sarah.ahmed@example.com", "x-Pass-12345")
        real = User.objects.create_user("real@customer.co.uk", "real@customer.co.uk", "x-Pass-12345")
        call_command("purge_demo_data", verbosity=0)
        self.assertTrue(User.objects.filter(pk=demo.pk).exists())
        call_command("purge_demo_data", "--confirm", verbosity=0)
        self.assertFalse(User.objects.filter(pk=demo.pk).exists())
        self.assertTrue(User.objects.filter(pk=real.pk).exists())  # real customers are never touched

    def test_homepage_works_with_an_empty_shop(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Product.objects.count(), 0)


# ---------------------------------------------------------------------------
# Attributes & variations
# ---------------------------------------------------------------------------
class VariationMixin(MediaTestMixin):
    def make_variable(self):
        self.metal = Attribute.objects.create(name="Metal Colour", display=Attribute.Display.SWATCHES)
        self.size = Attribute.objects.create(name="Ring Size", display=Attribute.Display.BUTTONS)
        self.rose = AttributeValue.objects.create(attribute=self.metal, value="Rose Gold", colour="#E0A899")
        self.white = AttributeValue.objects.create(attribute=self.metal, value="White Gold")
        self.m = AttributeValue.objects.create(attribute=self.size, value="M")
        self.cat = Category.objects.create(name="Rings")
        self.product = Product.objects.create(name="Oval Halo", sku="OVAL-HALO", category=self.cat, regular_price=0,
                                              product_type=Product.ProductType.VARIABLE)
        self.product.variation_attributes.set([self.metal, self.size])

    def add_variation(self, sku, values, price="1000.00", stock=2, **extra):
        v = ProductVariation.objects.create(product=self.product, sku=sku, regular_price=Decimal(price), stock_quantity=stock, **extra)
        v.attribute_values.set(values)
        self.product.sync_from_variations()
        return v


class VariationDashboardTests(VariationMixin, TestCase):
    def setUp(self):
        self.staff = shop_staff(User.objects.create_user("staff", password="x-Pass-12345", is_staff=True))
        self.client.force_login(self.staff)
        self.make_variable()

    def test_attribute_with_values_created_from_dashboard(self):
        data = {"name": "Diamond Shape", "slug": "", "display": "buttons", "sort_order": 0, "is_active": "on",
                "values-TOTAL_FORMS": "3", "values-INITIAL_FORMS": "0", "values-MIN_NUM_FORMS": "0", "values-MAX_NUM_FORMS": "1000",
                "values-0-value": "Oval", "values-0-sort_order": "0", "values-0-is_active": "on",
                "values-1-value": "Pear", "values-1-sort_order": "1", "values-1-is_active": "on",
                "values-2-value": "", "values-2-sort_order": "0", "values-2-is_active": "on"}
        r = self.client.post(reverse("dashboard:attribute_add"), data)
        self.assertRedirects(r, reverse("dashboard:attribute_list"))
        attr = Attribute.objects.get(name="Diamond Shape")
        self.assertEqual(list(attr.values.values_list("value", flat=True)), ["Oval", "Pear"])

    def test_blank_option_rows_with_changed_order_are_ignored(self):
        data = {"name": "Stone Colour", "slug": "", "display": "buttons", "sort_order": 0, "is_active": "on",
                "values-TOTAL_FORMS": "3", "values-INITIAL_FORMS": "0", "values-MIN_NUM_FORMS": "0", "values-MAX_NUM_FORMS": "1000",
                "values-0-value": "Blue", "values-0-sort_order": "0", "values-0-is_active": "on",
                "values-1-value": "", "values-1-sort_order": "5", "values-1-colour": "",
                "values-2-value": "", "values-2-sort_order": "6"}
        r = self.client.post(reverse("dashboard:attribute_add"), data)
        self.assertRedirects(r, reverse("dashboard:attribute_list"))
        self.assertEqual(list(Attribute.objects.get(name="Stone Colour").values.values_list("value", flat=True)), ["Blue"])

    def test_option_rows_with_a_colour_but_no_name_show_an_error_not_a_crash(self):
        data = {"name": "Stone Colour", "display": "swatches", "sort_order": 0,
                "values-TOTAL_FORMS": "2", "values-INITIAL_FORMS": "0", "values-MIN_NUM_FORMS": "0", "values-MAX_NUM_FORMS": "1000",
                "values-0-value": "", "values-0-colour": "#112233", "values-0-sort_order": "0",
                "values-1-value": "", "values-1-colour": "#445566", "values-1-sort_order": "1"}
        r = self.client.post(reverse("dashboard:attribute_add"), data)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "This field is required")
        self.assertFalse(Attribute.objects.filter(name="Stone Colour").exists())

    def test_duplicate_attribute_values_rejected(self):
        data = {"name": "Shape", "display": "buttons", "sort_order": 0,
                "values-TOTAL_FORMS": "2", "values-INITIAL_FORMS": "0", "values-MIN_NUM_FORMS": "0", "values-MAX_NUM_FORMS": "1000",
                "values-0-value": "Oval", "values-0-sort_order": "0", "values-1-value": "oval", "values-1-sort_order": "0"}
        r = self.client.post(reverse("dashboard:attribute_add"), data)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Attribute.objects.filter(name="Shape").exists())

    def variation_post(self, sku, metal, size, **extra):
        data = {f"attr_{self.metal.pk}": metal.pk, f"attr_{self.size.pk}": size.pk, "sku": sku, "regular_price": "1200",
                "sale_price": "", "stock_quantity": "3", "availability": "stock", "sort_order": "0", "is_active": "on"}
        data.update(extra)
        return self.client.post(reverse("dashboard:variation_add", args=[self.product.pk]), data)

    def test_add_variation_and_product_syncs(self):
        r = self.variation_post("oh-rose-m", self.rose, self.m)
        self.assertEqual(r.status_code, 302)
        v = ProductVariation.objects.get(sku="OH-ROSE-M")
        self.assertEqual(set(v.attribute_values.all()), {self.rose, self.m})
        self.product.refresh_from_db()
        self.assertEqual(self.product.regular_price, Decimal("1200"))
        self.assertEqual(self.product.stock_quantity, 3)

    def test_duplicate_combination_and_sku_rejected(self):
        self.variation_post("oh-rose-m", self.rose, self.m)
        r = self.variation_post("oh-other", self.rose, self.m)
        self.assertContains(r, "already exists")
        r = self.variation_post("oh-rose-m", self.white, self.m)
        self.assertContains(r, "already uses this SKU")
        r = self.variation_post("oval-halo", self.white, self.m)  # the parent product's SKU
        self.assertContains(r, "product already uses this SKU")
        self.assertEqual(ProductVariation.objects.count(), 1)

    def test_variations_never_created_automatically(self):
        self.client.get(reverse("dashboard:product_edit", args=[self.product.pk]))
        self.client.get(self.product.get_absolute_url())
        self.assertEqual(ProductVariation.objects.count(), 0)

    def test_pages_load(self):
        v = self.add_variation("OH-1", [self.rose, self.m])
        for url in [reverse("dashboard:attribute_list"), reverse("dashboard:attribute_add"),
                    reverse("dashboard:attribute_edit", args=[self.metal.pk]), reverse("dashboard:variation_list"),
                    reverse("dashboard:variation_add", args=[self.product.pk]),
                    reverse("dashboard:variation_edit", args=[self.product.pk, v.pk]),
                    reverse("dashboard:variation_delete", args=[self.product.pk, v.pk]),
                    reverse("dashboard:product_edit", args=[self.product.pk])]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_toggle_stock_and_delete(self):
        v = self.add_variation("OH-1", [self.rose, self.m])
        self.client.post(reverse("dashboard:variation_stock", args=[self.product.pk]), {f"stock_{v.pk}": "7"})
        v.refresh_from_db()
        self.assertEqual(v.stock_quantity, 7)
        self.client.post(reverse("dashboard:variation_toggle", args=[self.product.pk, v.pk]))
        v.refresh_from_db()
        self.assertFalse(v.is_active)
        self.client.post(reverse("dashboard:variation_delete", args=[self.product.pk, v.pk]))
        self.assertFalse(ProductVariation.objects.exists())


class VariationShopTests(VariationMixin, TestCase):
    def setUp(self):
        self.make_variable()

    def test_variable_product_hidden_until_it_has_an_active_variation(self):
        self.assertEqual(self.client.get(self.product.get_absolute_url()).status_code, 404)
        self.assertNotIn(self.product, Product.objects.active())
        self.add_variation("OH-1", [self.rose, self.m])
        r = self.client.get(self.product.get_absolute_url())
        self.assertContains(r, "variation-data")
        self.assertContains(r, "Rose Gold")

    def test_customer_buys_a_variation_and_stock_moves(self):
        v = self.add_variation("OH-1", [self.rose, self.m], price="1500.00", stock=2)
        self.add_variation("OH-2", [self.white, self.m], price="1700.00", stock=1)
        # Without JavaScript: the variation is found from the chosen options
        r = self.client.post(reverse("cart:add", args=[self.product.pk]),
                             {f"attr_{self.metal.slug}": self.rose.pk, f"attr_{self.size.slug}": self.m.pk, "quantity": 1})
        self.assertEqual(r.status_code, 302)
        cart = self.client.get(reverse("cart:detail"))
        self.assertContains(cart, "Rose Gold")
        self.client.post(reverse("orders:checkout"), CHECKOUT)
        order = Order.objects.get()
        item = order.items.get()
        self.assertEqual(item.variation, v)
        self.assertEqual(item.sku, "OH-1")
        self.assertIn("Rose Gold", item.variation_label)
        self.assertEqual(item.unit_price, Decimal("1500.00"))
        v.refresh_from_db()
        self.assertEqual(v.stock_quantity, 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 2)  # 1 + 1 across variations
        # Cancelling returns the variation's stock
        order.status = Order.Status.CANCELLED
        order.save()
        order.restore_stock()
        v.refresh_from_db()
        self.assertEqual(v.stock_quantity, 2)

    def test_unavailable_or_out_of_stock_variation_cannot_be_bought(self):
        v = self.add_variation("OH-1", [self.rose, self.m], stock=0)
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"variation": v.pk, "quantity": 1})
        self.assertEqual(len(self.client.session.get("cart", {})), 0)
        v.availability = ProductVariation.Availability.MADE_TO_ORDER
        v.save()
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"variation": v.pk, "quantity": 1})
        self.assertEqual(len(self.client.session.get("cart", {})), 1)

    def test_variation_of_another_product_rejected(self):
        other = Product.objects.create(name="Other", sku="OTHER", category=self.cat, regular_price=0,
                                       product_type=Product.ProductType.VARIABLE)
        foreign = ProductVariation.objects.create(product=other, sku="OTHER-1", regular_price=10, stock_quantity=5)
        self.add_variation("OH-1", [self.rose, self.m])
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"variation": foreign.pk, "quantity": 1})
        self.assertEqual(len(self.client.session.get("cart", {})), 0)


# ---------------------------------------------------------------------------
# Reviews
# ---------------------------------------------------------------------------
class ReviewWorkflowTests(MediaTestMixin, TestCase):
    def setUp(self):
        self.cat, self.yellow, self.rose_colour, self.product = make_catalogue()
        self.url = reverse("products:add_review", args=[self.product.slug])
        self.data = {"name": "Anna", "email": "anna@test.com", "rating": 5, "title": "Beautiful ring",
                     "body": "Exactly as pictured and beautifully made."}

    def test_guest_review_is_pending_and_hidden(self):
        self.client.post(self.url, self.data)
        review = Review.objects.get()
        self.assertEqual(review.status, Review.Status.PENDING)
        self.assertEqual(review.source, Review.Source.CUSTOMER)
        self.assertNotContains(self.client.get(self.product.get_absolute_url()), "Beautiful ring")

    def test_customer_cannot_approve_own_review(self):
        self.client.post(self.url, {**self.data, "status": "approved"})
        self.assertEqual(Review.objects.get().status, Review.Status.PENDING)
        user = User.objects.create_user("c@test.com", "c@test.com", "x-Pass-12345")
        self.client.force_login(user)
        review = Review.objects.get()
        r = self.client.post(reverse("dashboard:review_status", args=[review.pk, "approved"]))
        self.assertEqual(r.status_code, 403)
        review.refresh_from_db()
        self.assertEqual(review.status, Review.Status.PENDING)

    def test_spam_honeypot_duplicates_and_rate_limit(self):
        self.client.post(self.url, {**self.data, "website": "http://spam"})
        self.assertEqual(Review.objects.count(), 0)
        self.client.post(self.url, self.data)
        self.client.post(self.url, self.data)  # same email + product
        self.assertEqual(Review.objects.count(), 1)
        for i in range(5):
            self.client.post(self.url, {**self.data, "email": f"x{i}@test.com", "body": f"Different review text number {i}."})
        self.assertLessEqual(Review.objects.count(), 3)

    def test_staff_approve_reject_and_public_display(self):
        staff = shop_staff(User.objects.create_user("staff", password="x-Pass-12345", is_staff=True))
        self.client.post(self.url, self.data)
        review = Review.objects.get()
        self.client.force_login(staff)
        self.assertContains(self.client.get(reverse("dashboard:review_list"), {"status": "pending"}), "Beautiful ring")
        self.client.post(reverse("dashboard:review_status", args=[review.pk, "approved"]))
        self.client.logout()
        self.assertContains(self.client.get(self.product.get_absolute_url()), "Beautiful ring")
        self.client.force_login(staff)
        self.client.post(reverse("dashboard:review_status", args=[review.pk, "rejected"]))
        self.client.logout()
        self.assertNotContains(self.client.get(self.product.get_absolute_url()), "Beautiful ring")

    def test_customer_words_cannot_be_edited_by_staff(self):
        staff = shop_staff(User.objects.create_user("staff", password="x-Pass-12345", is_staff=True))
        self.client.post(self.url, self.data)
        review = Review.objects.get()
        self.client.force_login(staff)
        self.client.post(reverse("dashboard:review_edit", args=[review.pk]),
                         {"status": "approved", "title": "Edited", "body": "Edited text by staff."})
        review.refresh_from_db()
        self.assertEqual(review.title, "Beautiful ring")
        self.assertEqual(review.status, Review.Status.APPROVED)

    def test_admin_added_review_is_labelled(self):
        staff = shop_staff(User.objects.create_user("staff", password="x-Pass-12345", is_staff=True))
        self.client.force_login(staff)
        r = self.client.post(reverse("dashboard:review_add"), {
            "name": "Sarah A.", "email": "", "product": self.product.pk, "rating": 4, "title": "Told us in person",
            "body": "A lovely experience in the workshop.", "review_date": "2026-01-10", "status": "approved"})
        self.assertRedirects(r, reverse("dashboard:review_list"))
        review = Review.objects.get()
        self.assertEqual(review.source, Review.Source.ADMIN)
        self.assertEqual(review.created_by, staff)
        page = self.client.get(self.product.get_absolute_url())
        self.assertContains(page, "Told us in person")
        self.assertContains(page, "Added by our team")

    def test_delete_requires_permission(self):
        staff = shop_staff(User.objects.create_user("staff", password="x-Pass-12345", is_staff=True))
        self.client.post(self.url, self.data)
        review = Review.objects.get()
        self.client.force_login(staff)
        self.assertEqual(self.client.post(reverse("dashboard:review_delete", args=[review.pk])).status_code, 403)
        grant(staff, "delete_review")
        self.client.post(reverse("dashboard:review_delete", args=[review.pk]))
        self.assertFalse(Review.objects.exists())


# ---------------------------------------------------------------------------
# Orders: notes, cancel, refunds; billing address; customers; passwords
# ---------------------------------------------------------------------------
class OrderManagementTests(MediaTestMixin, TestCase):
    def setUp(self):
        self.cat, self.yellow, self.rose, self.product = make_catalogue()
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"colour": self.yellow.pk, "quantity": 2})
        self.client.post(reverse("orders:checkout", ), {
            **CHECKOUT, "billing_same_as_shipping": "", "billing_name": "Accounts Dept", "billing_line1": "9 Bill Road",
            "billing_city": "Leeds", "billing_postcode": "LS1 1AA", "billing_country": "United Kingdom"})
        self.order = Order.objects.get()
        self.staff = shop_staff(User.objects.create_user("staff", password="x-Pass-12345", is_staff=True))
        self.client.force_login(self.staff)
        self.url = reverse("dashboard:order_detail", args=[self.order.pk])

    def test_billing_address_saved_and_shown(self):
        self.assertFalse(self.order.billing_same_as_shipping)
        self.assertIn("9 Bill Road", self.order.billing_lines)
        page = self.client.get(self.url)
        self.assertContains(page, "9 Bill Road")
        pdf = self.client.get(reverse("dashboard:order_invoice", args=[self.order.pk]) + "?download=1")
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertIn("attachment", pdf["Content-Disposition"])

    def test_billing_required_when_not_same(self):
        self.client.logout()
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"colour": self.yellow.pk, "quantity": 1})
        r = self.client.post(reverse("orders:checkout"), {**CHECKOUT, "billing_same_as_shipping": ""})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Order.objects.count(), 1)

    def test_notes(self):
        self.client.post(self.url, {"action": "note", "note-text": "Customer called about engraving."})
        self.assertTrue(OrderNote.objects.filter(text__contains="engraving").exists())
        self.assertContains(self.client.get(self.url), "Customer called about engraving.")

    def test_cancel_restores_stock_once(self):
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 2)
        self.client.post(self.url, {"action": "cancel"})
        self.client.post(self.url, {"action": "cancel"})
        self.product.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.CANCELLED)
        self.assertEqual(self.product.stock_quantity, 4)

    def test_refund_needs_permission(self):
        data = {"action": "refund", "refund-amount": str(self.order.total), "refund-reason": "Changed mind",
                "refund-restock": "on", "refund-confirm": "on"}
        self.assertEqual(self.client.post(self.url, data).status_code, 403)
        self.assertFalse(Payment.objects.filter(status=Payment.Status.REFUNDED).exists())
        grant(self.staff, "process_refund")
        self.client.post(self.url, {"action": "payment", "payment-status": "succeeded",  # money received first
                                    "payment-amount": str(self.order.total)})
        self.client.post(self.url, data)
        self.order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(self.order.payment_status, Order.PaymentStatus.REFUNDED)
        self.assertEqual(Payment.objects.filter(status=Payment.Status.REFUNDED).count(), 1)
        self.assertEqual(self.product.stock_quantity, 4)

    def test_refund_cannot_exceed_total(self):
        grant(self.staff, "process_refund")
        self.client.post(self.url, {"action": "refund", "refund-amount": str(self.order.total + 1),
                                    "refund-reason": "x", "refund-confirm": "on"})
        self.assertFalse(Payment.objects.filter(status=Payment.Status.REFUNDED).exists())


class CustomerAndPasswordTests(TestCase):
    def setUp(self):
        self.staff = shop_staff(User.objects.create_user("staff", "staff@test.com", "x-Pass-12345", is_staff=True))
        self.customer = User.objects.create_user("c@test.com", "c@test.com", "x-Pass-12345", first_name="Cleo")
        self.client.force_login(self.staff)

    def test_customer_edit_requires_permission(self):
        url = reverse("dashboard:customer_edit", args=[self.customer.pk])
        self.assertEqual(self.client.get(url).status_code, 403)
        grant(self.staff, "change_user")
        r = self.client.post(url, {"first_name": "Cleopatra", "last_name": "Jones", "email": "cleo@test.com", "is_active": "on"})
        self.assertEqual(r.status_code, 302)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.first_name, "Cleopatra")
        self.assertEqual(self.customer.username, "cleo@test.com")

    def test_dashboard_password_change(self):
        url = reverse("dashboard:password")
        r = self.client.post(url, {"old_password": "wrong", "new_password1": "N3w-Secret-Pass!", "new_password2": "N3w-Secret-Pass!"})
        self.assertEqual(r.status_code, 200)
        r = self.client.post(url, {"old_password": "x-Pass-12345", "new_password1": "N3w-Secret-Pass!", "new_password2": "N3w-Secret-Pass!"})
        self.assertRedirects(r, url)
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.check_password("N3w-Secret-Pass!"))
        self.assertTrue(self.staff.password.startswith(("pbkdf2_", "argon2", "bcrypt", "scrypt")))
        self.assertEqual(self.client.get(url).status_code, 200)  # still signed in

    def test_password_reset_emails_link(self):
        self.client.logout()
        self.client.post(reverse("customers:password_reset"), {"email": "c@test.com"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/password-reset/", mail.outbox[0].body)
        mail.outbox.clear()
        self.client.post(reverse("customers:password_reset"), {"email": "nobody@test.com"})
        self.assertEqual(len(mail.outbox), 0)


# ---------------------------------------------------------------------------
# Website editing: homepage sections, page texts, pages, CSS, theme, contact
# ---------------------------------------------------------------------------
class WebsiteEditingTests(MediaTestMixin, TestCase):
    def setUp(self):
        self.staff = shop_staff(User.objects.create_user("staff", password="x-Pass-12345", is_staff=True))
        self.client.force_login(self.staff)
        HomeSection.ensure_builtins()

    def test_pages_load(self):
        page = Page.objects.create(title="Privacy", slug="privacy", body="Text")
        for url in [reverse("dashboard:home_sections"), reverse("dashboard:home_section_add"),
                    reverse("dashboard:home_section_edit", args=[HomeSection.objects.first().pk]),
                    reverse("dashboard:system_pages"), reverse("dashboard:system_page_edit", args=["product"]),
                    reverse("dashboard:page_list"), reverse("dashboard:page_add"), reverse("dashboard:page_edit", args=[page.pk]),
                    reverse("dashboard:message_list"), reverse("dashboard:password"), reverse("dashboard:footer_settings"),
                    reverse("dashboard:appearance")]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_hide_and_reorder_sections(self):
        hero = HomeSection.objects.get(kind="hero")
        self.client.post(reverse("dashboard:home_section_toggle", args=[hero.pk]))
        self.client.logout()
        self.assertNotContains(self.client.get("/"), 'class="hero-section"')
        self.client.force_login(self.staff)
        self.client.post(reverse("dashboard:home_section_toggle", args=[hero.pk]))
        faq = HomeSection.objects.get(kind="faq")
        before = list(HomeSection.objects.values_list("kind", flat=True))
        self.client.post(reverse("dashboard:home_section_move", args=[faq.pk, "up"]))
        after = list(HomeSection.objects.values_list("kind", flat=True))
        self.assertEqual(after.index("faq"), before.index("faq") - 1)

    def test_custom_section_added_and_builtin_protected(self):
        self.client.post(reverse("dashboard:home_section_add"), {"kind": "custom_text"})
        section = HomeSection.objects.get(kind="custom_text")

        def publish(**content):
            document = self.client.get(reverse("dashboard:home_section_edit", args=[section.pk])).context["editor"]["document"]
            document["content"].update({f"section:{k}": v for k, v in content.items()})
            return self.client.post(reverse("dashboard:home_section_draft", args=[section.pk]),
                                    {"action": "publish", "document": document}, content_type="application/json")

        r = publish(admin_title="Notice", anchor="notice", background_colour="#F0E6D2", eyebrow="News",
                    heading="Our new showroom is open", text="Come and see us.", button_text="Visit", button_url="/book-appointment/")
        self.assertEqual(r.status_code, 200)
        page = self.client.get("/")
        self.assertContains(page, "Our new showroom is open")
        self.assertContains(page, "#F0E6D2")
        hero = HomeSection.objects.get(kind="hero")
        self.client.post(reverse("dashboard:home_section_delete", args=[hero.pk]))
        self.assertTrue(HomeSection.objects.filter(kind="hero").exists())
        self.assertEqual(publish(background_colour="red").status_code, 400)  # invalid colour code

    def test_system_page_texts_show_on_site(self):
        page = SystemPage.get("shop")
        self.assertEqual(page.heading, "All jewellery")  # original wording by default
        self.client.post(reverse("dashboard:system_page_edit", args=["shop"]), {
            "eyebrow": "Fine jewellery", "heading": "Our rings", "intro": "Made in London.", "button_text": "", "button_url": "",
            "meta_title": "", "meta_description": "Rings made in Hatton Garden."})
        r = self.client.get(reverse("products:shop"))
        self.assertContains(r, "Our rings")
        self.assertContains(r, "Made in London.")
        self.assertContains(r, "Rings made in Hatton Garden.")

    def test_product_steps_editable(self):
        self.client.post(reverse("dashboard:system_page_edit", args=["product"]), {
            "step_labels": "Pick a ring\nPick a stone\nDone", "heading": "", "intro": ""})
        _, _, _, product = make_catalogue()
        self.assertContains(self.client.get(product.get_absolute_url()), "Pick a stone")

    def test_draft_page_text_hidden_from_visitors_but_menu_link_kept(self):
        Page.objects.create(title="Terms", slug="terms", body="Our draft terms.", is_published=False)
        NavLink.objects.create(location="footer_bottom", label="Terms & Conditions", url="/page/terms/")
        self.assertContains(self.client.get("/page/terms/"), "Our draft terms.")  # staff preview
        self.client.logout()
        # The original footer design keeps its links; a draft shows a short notice, never the draft text.
        r = self.client.get("/page/terms/")
        self.assertContains(r, "This page is being prepared")
        self.assertNotContains(r, "Our draft terms.")
        self.assertContains(self.client.get("/"), "Terms &amp; Conditions")
        Page.objects.filter(slug="terms").update(is_published=True)
        self.assertContains(self.client.get("/page/terms/"), "Our draft terms.")

    def test_page_with_blocks(self):
        r = self.client.post(reverse("dashboard:page_add"), {
            "title": "About us", "slug": "about", "intro": "Since 1990", "body": "We make rings.", "meta_description": "",
            "is_published": "on",
            "blocks-TOTAL_FORMS": "1", "blocks-INITIAL_FORMS": "0", "blocks-MIN_NUM_FORMS": "0", "blocks-MAX_NUM_FORMS": "1000",
            "blocks-0-kind": "text", "blocks-0-heading": "Our workshop", "blocks-0-text": "In Hatton Garden.",
            "blocks-0-button_text": "", "blocks-0-button_url": "", "blocks-0-sort_order": "0"})
        self.assertEqual(r.status_code, 302)
        self.client.logout()
        page = self.client.get("/about/")
        self.assertContains(page, "Since 1990")
        self.assertContains(page, "Our workshop")

    def test_custom_css_draft_preview_publish_and_scope(self):
        url = reverse("dashboard:css_edit", args=["shop"])
        self.assertEqual(self.client.get(url).status_code, 403)  # needs the CSS permission
        self.staff = grant(self.staff, "change_customstyle")
        self.client.force_login(self.staff)
        self.client.post(url, {"action": "save", "draft_css": ".shop-page h1 { color: #123456; }", "is_active": "on"})
        style = CustomStyle.objects.get(scope="shop")
        self.assertNotContains(self.client.get("/shop/"), "#123456")  # draft is not live
        self.assertContains(self.client.get(f"/shop/?css_preview={style.pk}"), "#123456")  # staff preview
        self.client.post(url, {"action": "publish", "draft_css": ".shop-page h1 { color: #123456; }", "is_active": "on"})
        self.client.logout()
        self.assertContains(self.client.get("/shop/"), "#123456")
        self.assertNotContains(self.client.get("/"), "#123456")  # scoped: not on the homepage
        self.assertNotContains(self.client.get(f"/?css_preview={style.pk}"), "Previewing draft CSS")  # visitors can't preview
        # publishing again keeps the old version as a revision, which can be loaded back
        self.client.force_login(self.staff)
        self.client.post(url, {"action": "publish", "draft_css": "body { margin: 0; }", "is_active": "on"})
        rev = CustomStyleRevision.objects.get(style=style)
        self.assertIn("#123456", rev.css)
        self.client.post(url, {"action": "revert", "revision": rev.pk})
        style.refresh_from_db()
        self.assertIn("#123456", style.draft_css)

    def test_css_cannot_break_out_of_style_tag(self):
        self.staff = grant(self.staff, "change_customstyle")
        self.client.force_login(self.staff)
        url = reverse("dashboard:css_edit", args=["global"])
        r = self.client.post(url, {"action": "publish", "draft_css": "</style><script>alert(1)</script>", "is_active": "on"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(CustomStyle.objects.filter(scope="global").exclude(css="").exists())

    def test_dashboard_theme_only_affects_dashboard(self):
        url = reverse("dashboard:theme")
        self.staff = grant(self.staff, "change_dashboardtheme")
        self.client.force_login(self.staff)
        data = {name: default for name, (_, default, _) in DashboardTheme.VARIABLES.items()}
        data["sidebar_background"] = "#112233"
        self.client.post(url, {**data, "action": "save"})
        self.assertContains(self.client.get(reverse("dashboard:home")), "--d-sidebar-bg: #112233")
        self.assertNotContains(self.client.get("/"), "#112233")
        r = self.client.post(url, {**data, "sidebar_background": "blue", "action": "save"})
        self.assertEqual(r.status_code, 200)
        self.client.post(url, {"action": "reset"})
        self.assertEqual(DashboardTheme.load().sidebar_background, "#1D2B4A")

    def test_settings_pages_only_change_their_own_fields(self):
        from apps.website.models import SiteSettings
        site = SiteSettings.load()
        site.phone = "+44 1 2 3"
        site.save()
        self.client.post(reverse("dashboard:footer_settings"), {
            "footer_col1_title": "Workshop", "footer_col2_title": "Care", "footer_col3_title": "Guides",
            "footer_contact_title": "Visit", "footer_button_text": "Book", "footer_note": "", "copyright_text": "© H",
            "credit_text": "", "facebook_url": "", "instagram_url": "", "tiktok_url": "", "pinterest_url": "", "youtube_url": ""})
        site.refresh_from_db()
        self.assertEqual(site.footer_col1_title, "Workshop")
        self.assertEqual(site.phone, "+44 1 2 3")

    def test_contact_form(self):
        self.client.logout()
        self.assertEqual(self.client.get("/contact/").status_code, 200)
        self.client.post("/contact/", {"name": "Bot", "email": "b@test.com", "message": "Buy cheap things now!", "website": "x"})
        self.assertEqual(ContactMessage.objects.count(), 0)
        r = self.client.post("/contact/", {"name": "Jo", "email": "jo@test.com", "phone": "", "subject": "Resize",
                                           "message": "Can you resize my ring please?"}, follow=True)
        self.assertContains(r, "message has been sent")
        self.assertEqual(ContactMessage.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.client.force_login(self.staff)
        msg = ContactMessage.objects.get()
        self.assertContains(self.client.get(reverse("dashboard:message_detail", args=[msg.pk])), "resize my ring")
        msg.refresh_from_db()
        self.assertTrue(msg.is_read)

    def test_faq_page(self):
        from apps.website.models import FAQ
        FAQ.objects.create(question="Do you resize?", answer="Yes.", group=FAQ.Group.ORDERS)
        self.assertContains(self.client.get("/faqs/"), "Do you resize?")


class ColourPickerRenderingTests(TestCase):
    """Colour fields must render as real colour pickers (type="color" must be the first type attribute)."""

    def test_theme_and_website_colours_render_as_pickers(self):
        from apps.dashboard.forms import DashboardThemeForm, SiteSettingsForm
        html = str(DashboardThemeForm()["sidebar_background"])
        self.assertTrue(html.startswith('<input type="color"'), html)
        self.assertEqual(html.count("type="), 1)
        form = SiteSettingsForm()
        colour_fields = [name for name in form.fields if name.startswith("colour_")]
        self.assertTrue(colour_fields)
        for name in colour_fields:
            self.assertTrue(str(form[name]).startswith('<input type="color"'), name)


@SQLITE_ONLY
class BackupCommandTests(TestCase):
    """backup_data must work both on an up-to-date database and on one not yet migrated (upgrade case)."""

    def run_backup(self):
        import io
        import tempfile
        from pathlib import Path
        tmp = tempfile.mkdtemp()
        out = io.StringIO()
        call_command("backup_data", output=tmp, no_media=True, stdout=out)
        folder = next(Path(tmp).iterdir())
        return folder, out.getvalue()

    def test_normal_backup_saves_copy_and_json(self):
        folder, _ = self.run_backup()
        self.assertTrue((folder / "db.sqlite3").exists())
        self.assertTrue((folder / "data.json").exists())

    def test_backup_before_migrate_does_not_crash(self):
        from unittest import mock
        fake_pending = [(mock.Mock(app_label="products", name="0003_new"), False)]
        with mock.patch("apps.website.management.commands.backup_data.pending_migrations", return_value=fake_pending):
            folder, output = self.run_backup()
        self.assertTrue((folder / "db.sqlite3").exists())
        self.assertFalse((folder / "data.json").exists())
        self.assertIn("python manage.py migrate", output)


@SQLITE_ONLY
class ImportOldDatabaseSafetyTests(TestCase):
    """import_old_database must never touch a database that already has data, and must check its input."""

    def test_refuses_missing_file_and_non_empty_database(self):
        import tempfile
        from pathlib import Path
        from django.core.management.base import CommandError
        with self.assertRaisesMessage(CommandError, "not found"):
            call_command("import_old_database", "/no/such/old.sqlite3")
        old = Path(tempfile.mkdtemp()) / "old.sqlite3"
        old.write_bytes(b"")
        with self.assertRaisesMessage(CommandError, "already has a database"):
            call_command("import_old_database", str(old))  # the test database already has tables


@unittest.skipUnless(connection.vendor == "postgresql", "PostgreSQL-specific backup behaviour")
class PostgresBackupTests(TestCase):
    def test_backup_on_postgresql_saves_json(self):
        import io
        import json
        import tempfile
        from pathlib import Path
        tmp = tempfile.mkdtemp()
        call_command("backup_data", output=tmp, no_media=True, stdout=io.StringIO())
        folder = next(Path(tmp).iterdir())
        self.assertFalse((folder / "db.sqlite3").exists())
        with (folder / "data.json").open(encoding="utf-8") as fh:
            self.assertIsInstance(json.load(fh), list)
