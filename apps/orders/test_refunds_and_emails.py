"""Refund limits, new-order emails and the chosen stone on every order document. No real email is ever sent:
Django's test runner replaces the email backend with an in-memory mailbox."""
import threading
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core import mail
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse

from apps.dashboard.tests.helpers import shop_staff
from apps.products.models import StoneOption
from apps.products.tests.helpers import MediaTestMixin, make_catalogue
from apps.website.models import SiteSettings

from .models import Order, OrderNote, Payment
from .services import RefundError, record_refund

User = get_user_model()
CHECKOUT = {"full_name": "Sam Doe", "email": "sam@test.com", "phone": "0770", "line1": "1 Street", "city": "London",
            "postcode": "EC1N 8DL", "country": "United Kingdom", "payment_method": "cod", "billing_same_as_shipping": "on"}


def make_order(total="1000.00"):
    return Order.objects.create(full_name="Sam", email="sam@test.com", phone="1", line1="1", city="London", postcode="E1",
                                subtotal=Decimal(total), total=Decimal(total))


def pay(order, amount, status="succeeded"):
    return Payment.objects.create(order=order, method="cod", amount=Decimal(amount), status=status)


def refunds(order):
    return [p.amount for p in Payment.objects.filter(order=order, status="refunded").order_by("pk")]


class RefundTests(TestCase):
    def setUp(self):
        self.staff = shop_staff(User.objects.create_user("staff", password="x-Pass-12345", is_staff=True))
        self.staff.user_permissions.add(Permission.objects.get(codename="process_refund"))
        self.client.force_login(self.staff)
        self.order = make_order()
        self.url = reverse("dashboard:order_detail", args=[self.order.pk])

    def refund(self, amount):
        return self.client.post(self.url, {"action": "refund", "refund-amount": amount, "refund-reason": "Test",
                                           "refund-confirm": "on"})

    def refund_as_payment(self, amount):
        return self.client.post(self.url, {"action": "payment", "payment-status": "refunded", "payment-amount": amount,
                                           "payment-transaction_reference": "R-1", "payment-note": "n"})

    def status(self):
        return Order.objects.get(pk=self.order.pk).payment_status

    def test_no_refund_before_money_is_received(self):
        pay(self.order, "1000", "pending")  # what Cash on Delivery creates at checkout
        pay(self.order, "1000", "failed")
        for send in (self.refund, self.refund_as_payment):
            self.assertContains(send("10"), "No payment has been recorded")
        self.assertEqual(refunds(self.order), [])
        self.client.post(self.url, {"action": "payment", "payment-status": "succeeded", "payment-amount": "1000"})
        self.assertEqual(self.refund("10").status_code, 302)

    def test_repeated_refunds_stop_at_the_amount_received(self):
        pay(self.order, "1000")
        self.assertContains(self.client.get(self.url), "Refundable now: <strong>£1,000.00</strong>")
        self.refund("600")
        self.assertEqual(self.status(), "unpaid")  # a partial refund does not change the payment status
        self.assertContains(self.refund("600"), "up to £400.00")
        self.assertContains(self.refund_as_payment("400.01"), "up to £400.00")
        self.refund_as_payment("400")
        self.assertEqual(refunds(self.order), [Decimal("600"), Decimal("400")])
        self.assertEqual(self.status(), "refunded")
        self.assertContains(self.refund("1"), "up to £0.00")
        self.assertEqual(OrderNote.objects.count(), 1)

    def test_limit_is_the_money_received_not_the_order_total(self):
        pay(self.order, "300")
        self.assertContains(self.refund("300.01"), "up to £300.00")
        self.refund("300")
        self.assertEqual(self.status(), "refunded")

    def test_limit_is_never_above_the_order_total(self):
        pay(self.order, "10000")  # typing mistake
        self.assertContains(self.refund("1000.01"), "up to £1000.00")

    def test_zero_and_negative_refunds_are_refused(self):
        pay(self.order, "1000")
        for amount in ("0", "-50"):
            self.refund(amount)
            self.refund_as_payment(amount)
        self.assertEqual(refunds(self.order), [])

    def test_old_over_refunded_order_is_kept_but_blocked(self):
        pay(self.order, "1000")
        for _ in range(3):
            pay(self.order, "1000", "refunded")
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.refund("1")
        self.assertEqual(refunds(self.order), [Decimal("1000")] * 3)

    def test_payment_form_refund_needs_permission(self):
        pay(self.order, "1000")
        self.staff.user_permissions.clear()
        self.refund_as_payment("10")
        self.assertEqual(self.refund("10").status_code, 403)
        self.assertEqual(refunds(self.order), [])


class DjangoAdminRefundTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser("root", "r@test.com", "x-Pass-12345"))
        self.order = make_order()

    def save(self, *new, existing=(), **changes):
        """Post the order page of /django-admin/. new: (status, amount) rows; existing: [(payment, changes)]."""
        url = reverse("admin:orders_order_change", args=[self.order.pk])
        form = self.client.get(url).context["adminform"].form
        data = {k: "" if form[k].value() is None else form[k].value() for k in form.fields}
        data = {k: v for k, v in data.items() if v is not False}
        data.update({"items-TOTAL_FORMS": 0, "items-INITIAL_FORMS": 0, **changes})
        rows = [{"id": p.pk, "method": "cod", "amount": p.amount, "status": p.status, **c} for p, c in existing]
        rows += [{"method": "cod", "amount": a, "status": s} for s, a in new]
        data.update({"payments-TOTAL_FORMS": len(rows), "payments-INITIAL_FORMS": len(existing)})
        for i, row in enumerate(rows):
            data.update({f"payments-{i}-{k}": v for k, v in {"order": self.order.pk, **row}.items()})
        return self.client.post(url, data)

    def test_same_limit_as_the_dashboard(self):
        self.assertContains(self.save(("refunded", "10")), "Refunds can&#x27;t be more")
        self.assertContains(self.save(("succeeded", "500"), ("refunded", "500.01")), "Refunds can&#x27;t be more")
        self.assertEqual(Payment.objects.count(), 0)
        self.assertEqual(self.save(("succeeded", "500"), ("refunded", "500")).status_code, 302)
        self.assertEqual(refunds(self.order), [Decimal("500")])

    def test_payment_already_refunded_cannot_be_removed_or_reduced(self):
        paid, back = pay(self.order, "500"), pay(self.order, "500", "refunded")
        self.assertContains(self.save(existing=[(paid, {"DELETE": "on"}), (back, {})]), "Refunds can&#x27;t be more")
        self.assertContains(self.save(existing=[(paid, {"amount": "400"}), (back, {})]), "Refunds can&#x27;t be more")
        self.assertEqual(self.save(existing=[(paid, {}), (back, {"DELETE": "on"})]).status_code, 302)

    def test_old_over_refunded_order_can_still_be_edited(self):
        paid, back = pay(self.order, "500"), pay(self.order, "900", "refunded")
        r = self.save(existing=[(paid, {}), (back, {"note": "checked"})], status="shipped")
        self.assertEqual(r.status_code, 302)
        back.refresh_from_db()
        self.assertEqual((back.note, back.amount), ("checked", Decimal("900")))


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentRefundTests(TransactionTestCase):
    """PostgreSQL only: many refunds of the same order at the same moment, on separate connections."""

    def test_simultaneous_refunds_never_exceed_the_payment(self):
        order = make_order()
        pay(order, "1000")
        start, results = threading.Barrier(10), []

        def go():
            try:
                start.wait()
                record_refund(order.pk, amount=Decimal("300"), staff=None, reason="x")
                results.append("ok")
            except RefundError:
                results.append("refused")
            finally:
                connection.close()
        threads = [threading.Thread(target=go) for _ in range(10)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual((results.count("ok"), results.count("refused")), (3, 7))
        self.assertEqual(sum(refunds(order)), Decimal("900"))


class OrderEmailAndStoneTests(MediaTestMixin, TestCase):
    def setUp(self):
        self.cat, self.yellow, self.rose, self.product = make_catalogue()
        self.stone = StoneOption.objects.create(name="Oval 1.5ct <VS1>", price=Decimal("500"))
        self.product.stone_options.add(self.stone)
        self.user = User.objects.create_user("sam@test.com", "sam@test.com", "x-Pass-12345")
        SiteSettings.load()
        SiteSettings.objects.update(email="orders@shop.test")

    def order(self, stone=True):
        self.client.post(reverse("cart:add", args=[self.product.pk]),
                         {"colour": self.yellow.pk, "quantity": 1, **({"stone": self.stone.pk} if stone else {})})
        r = self.client.post(reverse("orders:checkout"), CHECKOUT)
        order = Order.objects.get()
        self.assertRedirects(r, reverse("orders:confirmation", args=[order.number]))
        return order

    def test_customer_and_staff_emails(self):
        order = self.order()
        customer, staff = mail.outbox
        self.assertEqual((customer.to, staff.to), (["sam@test.com"], ["orders@shop.test"]))
        self.assertEqual(staff.reply_to, ["sam@test.com"])
        self.assertIn(order.number, staff.subject)
        for text in ["Sam Doe", "0770", "1 Street", "EC1N 8DL", self.product.name, self.product.sku, f"£{order.total:,.2f}",
                     "Cash on Delivery", "Stone: Oval 1.5ct <VS1>"]:
            self.assertIn(text, staff.body)
        self.assertIn("Stone: Oval 1.5ct <VS1>", customer.body)

    def test_no_staff_address_means_no_guess(self):
        SiteSettings.objects.update(email="")
        with self.assertLogs("apps.website.emails", "WARNING"):
            self.order()
        self.assertEqual([m.to for m in mail.outbox], [["sam@test.com"]])

    def test_mail_server_failure_never_loses_the_order_or_leaks_details(self):
        with mock.patch("django.core.mail.backends.locmem.EmailBackend.send_messages",
                        side_effect=OSError("password hunter2 refused for sam@test.com")), \
                self.assertLogs("apps.website.emails", "ERROR") as logs:
            self.order()
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(len(logs.output), 2)
        self.assertNotIn("hunter2", "".join(logs.output))
        self.assertNotIn("sam@test.com", "".join(logs.output))

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend", EMAIL_HOST="127.0.0.1", EMAIL_PORT=1)
    def test_unreachable_smtp_server(self):
        with self.assertLogs("apps.website.emails", "ERROR"):
            self.order()

    def test_stone_on_every_page_and_the_invoice(self):
        self.client.force_login(self.user)
        order = self.order()
        shown = "Stone: Oval 1.5ct &lt;VS1&gt;"
        self.assertContains(self.client.get(reverse("orders:confirmation", args=[order.number])), shown)
        self.assertContains(self.client.get(reverse("customers:order_detail", args=[order.number])), shown)
        self.client.force_login(shop_staff(User.objects.create_user("staff", password="x", is_staff=True)))
        self.assertContains(self.client.get(reverse("dashboard:order_detail", args=[order.pk])), shown)
        from reportlab.platypus import Paragraph
        with mock.patch("apps.orders.invoice.Paragraph", side_effect=Paragraph) as paragraph:
            r = self.client.get(reverse("dashboard:order_invoice", args=[order.pk]))
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertTrue(any(shown in call.args[0] for call in paragraph.call_args_list))

    def test_order_without_stone_is_unchanged(self):
        self.assertNotIn("Stone", self.order(stone=False).items.get().options)
