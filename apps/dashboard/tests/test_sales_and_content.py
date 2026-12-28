from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from apps.dashboard.tests.helpers import shop_staff
from apps.orders.models import Coupon, Order, Payment
from apps.products.models import RingSize
from apps.products.tests.helpers import MediaTestMixin, make_catalogue
from apps.website.models import FAQ, HomePage, NavLink, SiteSettings

User = get_user_model()


class OrderManagementTests(MediaTestMixin, TestCase):
    def setUp(self):
        self.staff = shop_staff(User.objects.create_user("staff", password="x-Pass-12345", is_staff=True))
        self.cat, self.yellow, self.rose, self.product = make_catalogue()
        self.size = RingSize.objects.create(name="L")
        self.product.ring_sizes.add(self.size)
        # place an order through the real shop
        self.client.post(reverse("cart:add", args=[self.product.pk]),
                         {"colour": self.yellow.pk, "size": self.size.pk, "quantity": 2})
        self.client.post(reverse("orders:checkout"), {
            "full_name": "Sam Doe", "email": "sam@test.com", "phone": "0770", "line1": "1 Street", "city": "London",
            "postcode": "EC1N 8DL", "country": "United Kingdom", "payment_method": "cod", "billing_same_as_shipping": "on"})
        self.order = Order.objects.get()
        self.client.force_login(self.staff)

    def test_order_pages(self):
        self.assertContains(self.client.get(reverse("dashboard:order_list")), self.order.number)
        self.assertContains(self.client.get(reverse("dashboard:order_list"), {"q": "sam@test"}), self.order.number)
        self.assertNotContains(self.client.get(reverse("dashboard:order_list"), {"status": "shipped"}), self.order.number)
        r = self.client.get(reverse("dashboard:order_detail", args=[self.order.pk]))
        self.assertContains(r, "Sam Doe")
        self.assertContains(r, "18K Yellow Gold · Size L")
        pdf = self.client.get(reverse("dashboard:order_invoice", args=[self.order.pk]))
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))

    def test_status_update_emails_customer(self):
        mail.outbox.clear()
        self.client.post(reverse("dashboard:order_detail", args=[self.order.pk]),
                         {"action": "status", "status": "shipped", "staff_note": "DPD 123", "notify_customer": "on"})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "shipped")
        self.assertEqual(len(mail.outbox), 1)

    def test_cancel_restores_stock_once_and_cannot_reopen(self):
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 2)  # 4 - 2
        url = reverse("dashboard:order_detail", args=[self.order.pk])
        self.client.post(url, {"action": "status", "status": "cancelled"})
        self.client.post(url, {"action": "status", "status": "cancelled"})
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)
        self.client.post(url, {"action": "status", "status": "pending"})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "cancelled")

    def test_record_payment_marks_paid(self):
        self.client.post(reverse("dashboard:order_detail", args=[self.order.pk]),
                         {"action": "payment", "payment-status": "succeeded", "payment-amount": str(self.order.total),
                          "payment-transaction_reference": "CASH-1"})
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, "paid")
        self.assertTrue(Payment.objects.filter(order=self.order, status="succeeded", transaction_reference="CASH-1").exists())

    def test_overview_shows_sales(self):
        r = self.client.get(reverse("dashboard:home"))
        self.assertContains(r, self.order.number)
        self.assertContains(r, "Sales — last 30 days")


class CustomerAndContentTests(TestCase):
    def setUp(self):
        self.staff = shop_staff(User.objects.create_user("staff", password="x-Pass-12345", is_staff=True))
        self.customer = User.objects.create_user("c@test.com", "c@test.com", "x-Pass-12345", first_name="Cleo")
        self.client.force_login(self.staff)

    def test_customer_list_detail_and_block(self):
        self.assertContains(self.client.get(reverse("dashboard:customer_list"), {"q": "cleo"}), "c@test.com")
        url = reverse("dashboard:customer_detail", args=[self.customer.pk])
        self.assertContains(self.client.get(url), "Cleo")
        # Blocking needs the "Can change user" permission
        self.assertEqual(self.client.post(url).status_code, 403)
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_active)
        from django.contrib.auth.models import Permission
        self.staff.user_permissions.add(Permission.objects.get(codename="change_user"))
        self.client.post(url)
        self.customer.refresh_from_db()
        self.assertFalse(self.customer.is_active)

    def test_site_settings_change_shows_on_website(self):
        data = {f.name: getattr(SiteSettings.load(), f.name) for f in SiteSettings._meta.fields
                if f.name != "id" and not f.name in ("logo", "favicon")}
        data = {k: ("" if v is None else v) for k, v in data.items()}
        data["announcement_left"] = "Winter sale now on"
        data["phone"] = "+44 20 1234 5678"
        r = self.client.post(reverse("dashboard:site_settings"), data)
        self.assertEqual(r.status_code, 302)
        page = self.client.get("/")
        self.assertContains(page, "Winter sale now on")
        self.assertContains(page, "+44 20 1234 5678")

    def test_homepage_edit_shows_on_website(self):
        home = HomePage.load()
        data = {f.name: getattr(home, f.attname) for f in HomePage._meta.fields if f.name != "id" and "image" not in f.name}
        data = {k: ("" if v is None else v) for k, v in data.items()}
        data["hero_heading"] = "Rings made in London"
        self.assertEqual(self.client.post(reverse("dashboard:homepage"), data).status_code, 302)
        self.assertContains(self.client.get("/"), "Rings made in London")

    def test_generic_crud_faq_link_coupon(self):
        self.client.post(reverse("dashboard:resource_add", args=["faqs"]),
                         {"group": "orders", "question": "Do you engrave?", "answer": "Yes, free.", "sort_order": 0, "is_active": "on"})
        self.client.post(reverse("dashboard:resource_add", args=["links"]),
                         {"location": "header", "label": "Sale", "url": "/shop/?label=sale", "sort_order": 9, "is_active": "on"})
        home = self.client.get("/")
        self.assertContains(home, "Do you engrave?")
        self.assertContains(home, "SALE")
        r = self.client.post(reverse("dashboard:resource_add", args=["coupons"]),
                             {"code": "spring", "kind": "percent", "value": "150", "minimum_order": "0"})
        self.assertContains(r, "cannot be more than 100")
        self.client.post(reverse("dashboard:resource_add", args=["coupons"]),
                         {"code": "spring", "kind": "percent", "value": "15", "minimum_order": "0", "is_active": "on"})
        self.assertTrue(Coupon.objects.filter(code="SPRING").exists())
        faq = FAQ.objects.get()
        self.client.post(reverse("dashboard:resource_toggle", args=["faqs", faq.pk, "is_active"]))
        self.assertNotContains(self.client.get("/"), f'for="faq-{faq.pk}"')
        link = NavLink.objects.get()
        self.client.post(reverse("dashboard:resource_delete", args=["links", link.pk]))
        self.assertFalse(NavLink.objects.exists())

    def test_toggle_rejects_unknown_field(self):
        faq = FAQ.objects.create(question="Q", answer="A")
        r = self.client.post(reverse("dashboard:resource_toggle", args=["faqs", faq.pk, "question"]))
        self.assertEqual(r.status_code, 404)
