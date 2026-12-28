"""From the bag to a paid order, with everything that can go wrong on the way."""
import json
import re
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.dashboard.tests.helpers import allow_staff, shop_staff
from apps.orders.invoice import build_invoice_pdf
from apps.orders.models import Coupon, Order, Payment
from apps.payments import services
from apps.payments.eligibility import Options
from apps.payments.gateways.jazzcash import sign
from apps.payments.models import Currency, PaymentProvider
from apps.products.models import Product
from apps.products.tests.helpers import MediaTestMixin, make_catalogue
from apps.website.models import SiteSettings

from .test_rules import ready
from .web import Web, with_rates

ADDRESS = {"full_name": "Ann Lee", "email": "ann@x.test", "phone": "0123", "line1": "1 Road", "city": "Boston", "postcode": "02108",
           "country": "United States", "billing_same_as_shipping": "on"}
CHECKOUT, OPTIONS = "/checkout/", "/checkout/payment-options/"


class FlowCase(MediaTestMixin, TestCase):
    def setUp(self):
        self.web = with_rates(Web())
        self.web.__enter__()
        self.addCleanup(self.web.__exit__)
        _, self.colour, _, self.product = make_catalogue()
        Product.objects.filter(pk=self.product.pk).update(stock_quantity=3)
        site = SiteSettings.load()
        site.email = "shop@x.test"
        site.save()
        self.stripe = ready("stripe")
        self.fill()

    def fill(self, client=None, quantity=1):
        client = client or self.client
        client.post(reverse("cart:add", args=[self.product.pk]), {"colour": self.colour.pk, "quantity": quantity})

    def total(self):
        from types import SimpleNamespace

        from apps.cart.cart import Cart

        return Cart(SimpleNamespace(session=self.client.session)).total

    def stock(self):
        return Product.objects.get(pk=self.product.pk).stock_quantity

    def answer(self, paid=True, amount=None, reference="cs_1", currency="usd", status=None):
        def session(_):
            payment = Payment.objects.get(provider_reference=reference)
            return {"id": reference, "client_reference_id": payment.token, "payment_status": "paid" if paid else "unpaid",
                    "status": status or ("complete" if paid else "open"), "payment_intent": f"pi_{reference}", "currency": currency,
                    "amount_total": amount if amount is not None else int(payment.charge_amount * 100)}
        self.web.on("GET", f"checkout/sessions/{reference}", session)

    def order(self, reference="cs_1", currency="USD", **change):
        self.web.on("POST", "/v1/checkout/sessions", {"id": reference, "url": "https://checkout.stripe.com/c/1"})
        quote = re.search(r'name="quote" value="([^"]+)"', self.client.get(OPTIONS, {"country": "United States", "currency": currency}).content.decode())[1]
        return self.client.post(CHECKOUT, {**ADDRESS, "currency": currency, "quote": quote, "payment_method": "stripe", **change})

    def back(self, payment, **more):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.get(reverse("payments:return", args=[payment.token]), more)


class CheckoutTests(FlowCase):
    def test_options_follow_country_and_currency(self):
        ready("jazzcash", "PK", ["PKR"])
        page = self.client.get(OPTIONS, {"country": "United States", "currency": "USD"}).content.decode()
        usd = f"${self.total() * Decimal('1.3'):,.2f} USD"
        self.assertIn(usd, page)
        self.assertNotIn("JazzCash", page)
        self.assertNotIn("PKR", page)
        page = self.client.get(OPTIONS, {"country": "Pakistan", "currency": "PKR"}).content.decode()
        self.assertIn("JazzCash", page)
        self.assertIn("exchangerate-api.com", page)  # they ask for this link
        self.assertNotIn("Cash on Delivery</strong>", page)  # pounds only
        self.assertIn("Choose your country", self.client.get(OPTIONS).content.decode())

    def test_first_page_shows_pounds_and_real_choices(self):
        page = self.client.get(CHECKOUT)
        self.assertContains(page, 'value="stripe"')
        self.assertContains(page, 'value="cod"')
        self.assertContains(page, f'value="GBP {self.total()}"')

    def test_pay_in_dollars(self):
        total = self.total()
        with self.captureOnCommitCallbacks(execute=True):
            answer = self.order()
        self.assertRedirects(answer, "https://checkout.stripe.com/c/1", fetch_redirect_response=False)
        order, payment = Order.objects.get(), Payment.objects.get()
        self.assertEqual((order.total, order.payment_status, order.payment_name), (total, "unpaid", "Stripe"))
        self.assertEqual((payment.amount, payment.currency, payment.charge_amount, payment.exchange_rate, payment.status),
                         (total, "USD", (total * Decimal("1.3")).quantize(Decimal("0.01")), Decimal("1.3"), "pending"))
        self.assertEqual((mail.outbox, self.stock()), ([], 2))  # no “thank you” before the money is there
        self.answer(paid=False)
        self.assertContains(self.client.get(self.back(payment).url), "isn&#x27;t confirmed yet".replace("&#x27;", "'"))
        self.answer()
        self.assertRedirects(self.back(payment), reverse("orders:confirmation", args=[order.number]))
        self.back(payment)  # reloading changes nothing
        order.refresh_from_db()
        self.assertEqual((order.payment_status, order.status, order.payment_deadline, order.amount_paid), ("paid", "pending", None, total))
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["ann@x.test", "shop@x.test"])
        self.assertIn(order.charged, mail.outbox[0].body)
        self.assertContains(self.client.get(reverse("orders:confirmation", args=[order.number])), "Thank you, Ann Lee")
        self.assertTrue(build_invoice_pdf(order).startswith(b"%PDF"))

    def test_the_amount_never_changes_without_showing_it(self):
        self.client.get(OPTIONS, {"country": "United States", "currency": "USD"})
        for quote in ("USD 1.00", "GBP 1.00", ""):
            answer = self.client.post(CHECKOUT, {**ADDRESS, "currency": "USD", "quote": quote, "payment_method": "stripe"})
            self.assertContains(answer, "The amount has changed. You now pay $")
        Product.objects.filter(pk=self.product.pk).update(regular_price=5)
        self.assertContains(self.client.post(CHECKOUT, {**ADDRESS, "currency": "GBP", "quote": "GBP 1195.00", "payment_method": "cod"}), "The amount has changed")
        self.assertEqual(Order.objects.count(), 0)

    def test_the_server_refuses_what_the_page_would_not_offer(self):
        ready("jazzcash", "PK", ["PKR"])
        for change, text in (({"payment_method": "jazzcash"}, "choose a way to pay"), ({"currency": "AUD"}, "now shown in"),
                             ({"payment_method": "cod"}, "choose a way to pay"), ({"payment_method": "nothing"}, "choose a way to pay"),
                             ({"country": "Narnia"}, "Select a valid choice")):
            answer = self.client.post(CHECKOUT, {**ADDRESS, "currency": "USD", "quote": "x", "payment_method": "stripe", **change})
            self.assertContains(answer, text, msg_prefix=str(change))
        self.assertEqual(Order.objects.count(), 0)

    def test_no_way_to_pay_is_said_plainly(self):
        PaymentProvider.objects.update(reach="only", countries=["GB"])
        page = self.client.get(OPTIONS, {"country": "France"})
        self.assertContains(page, "no way to pay on this website for France")
        self.assertContains(self.client.post(CHECKOUT, {**ADDRESS, "payment_method": "cod"}), "contact us")
        self.assertEqual(Order.objects.count(), 0)

    def test_without_javascript(self):
        answer = self.client.post(CHECKOUT, {**ADDRESS, "update": "1", "currency": "USD"})
        self.assertContains(answer, "USD")
        self.assertNotContains(answer, "errorlist")
        self.assertContains(answer, 'value="Ann Lee"')
        self.assertEqual(Order.objects.count(), 0)

    def test_provider_down_keeps_the_order_and_offers_another_way(self):
        self.web.on("POST", "/v1/checkout/sessions", {"error": {"code": "x"}}, status=500)
        quote = f"USD {(self.total() * Decimal('1.3')).quantize(Decimal('0.01'))}"
        self.client.get(OPTIONS, {"country": "United States", "currency": "USD"})
        answer = self.client.post(CHECKOUT, {**ADDRESS, "currency": "USD", "quote": quote, "payment_method": "stripe"})
        order = Order.objects.get()
        self.assertRedirects(answer, reverse("payments:pay", args=[order.number]))
        self.assertEqual(Payment.objects.get().status, "failed")
        # ... and cash on delivery works from there
        with self.captureOnCommitCallbacks(execute=True):
            answer = self.client.post(reverse("payments:pay", args=[order.number]), {"currency": "GBP", "quote": f"GBP {order.total}", "payment_method": "cod"})
        self.assertRedirects(answer, reverse("orders:confirmation", args=[order.number]))
        order.refresh_from_db()
        self.assertEqual((order.payment_method, order.payment_name, order.payment_deadline, len(mail.outbox)), ("cod", "Cash on Delivery", None, 2))
        self.assertRedirects(self.client.get(reverse("payments:pay", args=[order.number])), reverse("orders:confirmation", args=[order.number]))

    def test_bank_transfer_shows_instructions(self):
        bank = ready("bank-transfer", currencies=["GBP", "EUR"])
        bank.set_keys({"instructions": "IBAN GB00 TEST"})
        bank.save()
        page = self.client.get(OPTIONS, {"country": "Germany", "currency": "EUR"}).content.decode()
        quote = re.search(r'name="quote" value="([^"]+)"', page)[1]
        answer = self.client.post(CHECKOUT, {**ADDRESS, "country": "Germany", "currency": "EUR", "quote": quote, "payment_method": bank.code}, follow=True)
        self.assertContains(answer, "IBAN GB00 TEST")
        self.assertContains(answer, Payment.objects.get().charge_text)
        self.assertIn("IBAN GB00 TEST", mail.outbox[0].body)

    def test_test_mode_is_only_for_the_owner(self):
        PaymentProvider.objects.filter(pk=self.stripe.pk).update(is_live=False)
        self.assertNotContains(self.client.get(OPTIONS, {"country": "France"}), "Stripe")
        allow_staff()
        owner = get_user_model().objects.get(username="the-owner")
        self.client.force_login(owner)
        self.fill()
        self.assertContains(self.client.get(OPTIONS, {"country": "France"}), "Test mode, only you see this")
        self.order()
        self.answer()
        self.back(Payment.objects.get())
        self.assertIn("TEST", Order.objects.get().notes.get().text)
        self.assertTrue(PaymentProvider.objects.get(pk=self.stripe.pk).trial_at)


class MoneyTests(FlowCase):
    def setUp(self):
        super().setUp()
        self.order()
        self.placed, self.payment = Order.objects.get(), Payment.objects.get()

    def hook(self, reference="cs_1", signed=True, code="stripe"):
        import hashlib
        import hmac
        import time

        body, stamp = json.dumps({"data": {"object": {"object": "checkout.session", "id": reference}}}), int(time.time())
        secret = b"webhook_secret-value" if signed else b"guess"
        signature = f"t={stamp},v1={hmac.new(secret, f'{stamp}.{body}'.encode(), hashlib.sha256).hexdigest()}"
        with self.captureOnCommitCallbacks(execute=True):
            return Client(enforce_csrf_checks=True).post(f"/payments/webhook/{code}/", body, content_type="application/json", headers={"Stripe-Signature": signature})

    def state(self):
        self.placed.refresh_from_db()
        self.payment.refresh_from_db()
        return self.placed.payment_status, self.payment.status

    def test_webhook_marks_paid_once(self):
        self.answer()
        self.assertEqual(self.hook(signed=False).status_code, 400)
        self.assertEqual(self.state(), ("unpaid", "pending"))
        self.assertEqual([self.hook().status_code for _ in range(3)], [200, 200, 200])
        self.assertEqual((self.state(), len(mail.outbox)), (("paid", "succeeded"), 2))
        self.assertEqual((self.hook("cs_unknown").status_code, self.hook(code="cod").status_code, self.hook(code="nope").status_code), (200, 404, 404))

    def test_webhook_asks_to_come_again_when_the_provider_is_silent(self):
        self.assertEqual(self.hook().status_code, 503)

    def test_a_signed_message_alone_is_not_enough(self):
        self.answer(paid=False)
        self.hook()
        self.assertEqual(self.state(), ("unpaid", "pending"))

    def test_wrong_amount_or_currency_is_never_paid(self):
        for change in ({"amount": 100}, {"currency": "gbp"}):
            self.answer(**change)
            self.back(self.payment)
            self.back(self.payment)
            self.assertEqual(self.state()[0], "unpaid", change)
        self.assertEqual(self.placed.notes.count(), 1)  # said once
        self.assertEqual([m.subject.split()[1] for m in mail.outbox], ["check"])

    def test_paid_after_cancelling_is_told_to_staff(self):
        self.answer(paid=False)
        Order.objects.update(status="cancelled")
        self.answer()
        self.back(self.payment)
        self.assertEqual(self.state(), ("paid", "succeeded"))
        self.assertIn("after this order was cancelled", self.placed.notes.get().text)
        self.assertEqual([m.to for m in mail.outbox], [["shop@x.test"]])

    def test_try_again_closes_the_first_try(self):
        self.answer(paid=False)
        self.web.on("POST", "cs_1/expire", {"status": "expired"})
        self.assertRedirects(self.back(self.payment, stopped=1), reverse("payments:pay", args=[self.placed.number]))
        self.web.on("POST", "/v1/checkout/sessions", {"id": "cs_2", "url": "https://checkout.stripe.com/c/2"}).on("POST", "cs_1/expire", {"status": "expired"})
        quote = f"USD {self.payment.charge_amount}"
        answer = self.client.post(reverse("payments:pay", args=[self.placed.number]), {"currency": "USD", "quote": quote, "payment_method": "stripe"})
        self.assertRedirects(answer, "https://checkout.stripe.com/c/2", fetch_redirect_response=False)
        self.assertEqual(self.state()[1], "failed")
        self.assertEqual((Order.objects.count(), self.stock()), (1, 2))
        # both paid after all: the second is pointed out
        self.answer(reference="cs_2")
        self.back(Payment.objects.get(provider_reference="cs_2"))
        self.answer()
        self.back(self.payment)
        self.assertIn("already paid", self.placed.notes.get().text)

    def test_paid_meanwhile_is_noticed_before_a_second_try(self):
        self.answer()
        answer = self.client.post(reverse("payments:pay", args=[self.placed.number]), {"currency": "USD", "quote": f"USD {self.payment.charge_amount}", "payment_method": "stripe"})
        self.assertRedirects(answer, reverse("orders:confirmation", args=[self.placed.number]))
        self.assertEqual(Payment.objects.count(), 1)

    def late(self, **delta):
        then = timezone.now() - timedelta(**delta)
        Order.objects.update(payment_deadline=then)
        Payment.objects.update(created_at=then - timedelta(hours=1))

    def test_unpaid_order_gives_everything_back(self):
        coupon = Coupon.objects.create(code="TEN", value=10, used_count=1)
        Order.objects.update(coupon=coupon)
        self.answer(paid=False)
        self.web.on("POST", "cs_1/expire", {"status": "expired"})
        services.release_unpaid()
        self.assertEqual(self.stock(), 2)  # still in time
        self.late(minutes=1)
        services.release_unpaid()
        services.release_unpaid()
        self.assertEqual((self.state(), self.placed.status, self.stock()), (("unpaid", "failed"), "cancelled", 3))
        self.assertEqual(Coupon.objects.get().used_count, 0)
        self.assertRedirects(self.client.get(reverse("payments:pay", args=[self.placed.number])), reverse("orders:confirmation", args=[self.placed.number]))
        self.assertContains(self.client.get(reverse("orders:confirmation", args=[self.placed.number])), "This order was cancelled")

    def test_a_paid_order_is_never_released(self):
        self.answer()
        self.late(hours=2)
        services.release_unpaid()
        self.assertEqual((self.state()[0], self.placed.status, self.stock()), ("paid", "pending", 2))

    def test_silent_provider_waits_a_day_and_is_not_asked_on_every_page(self):
        self.late(minutes=5)
        services.release_unpaid()
        sent = len(self.web.sent)
        services.release_unpaid()
        self.assertEqual((len(self.web.sent), self.stock()), (sent, 2))
        self.late(hours=30)
        services.release_unpaid()
        self.assertEqual(self.stock(), 3)
        self.assertIn("could not be asked", self.placed.notes.get().text)

    def test_stock_comes_back_when_somebody_looks_at_a_sold_out_product(self):
        Product.objects.filter(pk=self.product.pk).update(stock_quantity=0, made_to_order=False)
        self.answer(paid=False, status="expired")
        self.late(minutes=1)
        self.assertEqual(self.client.get(self.product.get_absolute_url()).status_code, 200)
        self.assertEqual(self.stock(), 1)

    def test_other_visitors_see_nothing_of_the_order(self):
        self.answer()
        stranger = Client()
        self.assertEqual(stranger.get(reverse("payments:pay", args=[self.placed.number])).status_code, 404)
        self.assertEqual(stranger.get("/payments/return/unknown/").status_code, 404)
        page = stranger.get(reverse("payments:return", args=[self.payment.token]))
        self.assertContains(page, "received your payment")
        self.assertNotContains(page, "Ann Lee")

    def test_cancelling_in_the_dashboard_closes_the_payment_page(self):
        allow_staff()
        self.client.force_login(get_user_model().objects.get(username="the-owner"))
        self.answer(paid=False)
        self.web.on("POST", "cs_1/expire", {"status": "expired"})
        self.client.post(reverse("dashboard:order_detail", args=[self.placed.pk]), {"action": "cancel"})
        self.assertEqual(self.state()[1], "failed")
        self.assertEqual(len(self.web.bodies("POST", "cs_1/expire")), 1)
        page = self.client.get(reverse("dashboard:order_detail", args=[self.placed.pk]))
        self.assertContains(page, self.payment.charge_text)


class JazzCashFlowTests(FlowCase):
    def test_form_out_and_signed_form_back(self):
        ready("jazzcash", "PK", ["PKR"])
        page = self.client.get(OPTIONS, {"country": "Pakistan", "currency": "PKR"}).content.decode()
        quote = re.search(r'name="quote" value="([^"]+)"', page)[1]
        answer = self.client.post(CHECKOUT, {**ADDRESS, "country": "Pakistan", "currency": "PKR", "quote": quote, "payment_method": "jazzcash"})
        self.assertContains(answer, 'action="https://payments.jazzcash.com.pk/')
        self.assertNotContains(answer, "salt-value")
        payment = Payment.objects.get()
        fields = {"pp_ResponseCode": "000", "pp_TxnRefNo": payment.provider_reference, "pp_Amount": str(int(payment.charge_amount * 100)), "pp_TxnCurrency": "PKR"}
        address = reverse("payments:return", args=[payment.token])
        elsewhere = Client(enforce_csrf_checks=True)  # a form from another website arrives without cookies
        self.web.on("POST", "PaymentInquiry", {})
        answer = elsewhere.post(address, {**fields, "pp_SecureHash": "0" * 64})
        self.assertEqual((answer.status_code, Payment.objects.get().status), (302, "pending"))
        self.assertNotIn("sessionid", answer.cookies)
        answer = elsewhere.post(address, {**fields, "pp_SecureHash": sign(fields, "salt-value")})
        self.assertEqual((answer.url, Payment.objects.get().status, Order.objects.get().payment_status), (address, "succeeded", "paid"))
        self.assertRedirects(self.client.get(address), reverse("orders:confirmation", args=[Order.objects.get().number]))


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class DashboardTests(TestCase):
    PASSWORD = "x-Pass-12345"

    def setUp(self):
        self.web = with_rates(Web())
        self.web.__enter__()
        self.addCleanup(self.web.__exit__)
        allow_staff()
        self.owner = get_user_model().objects.get(username="the-owner")
        self.owner.set_password(self.PASSWORD)
        self.owner.save()
        self.client.force_login(self.owner)
        self.web.on("GET", "/v1/account", {"country": "GB"}).on("GET", "country_specs/GB", {"supported_payment_currencies": ["gbp", "usd", "eur"]})

    def save(self, address="/dashboard/payments/add/stripe/", **change):
        return self.client.post(address, {"name": "Card", "merchant_country": "GB", "methods": ["visa", "mastercard"], "currencies": ["GBP", "USD"], "reach": "all",
                                          "sort_order": 1, "key_secret_key": "sk_test_abc123", "password": self.PASSWORD, **change}, follow=True)

    def test_add_test_switch_on_and_go_live(self):
        page = self.save()
        self.assertContains(page, "the connection works")
        self.assertNotContains(page, "sk_test_abc123")
        self.assertContains(page, "http://testserver/payments/webhook/stripe/")
        provider = PaymentProvider.objects.get(adapter="stripe")
        self.assertEqual((provider.keys["secret_key"], provider.is_enabled, provider.problems, provider.facts["currencies"]), ("sk_test_abc123", False, [], ["GBP", "USD", "EUR"]))
        self.client.post("/dashboard/payments/", {"action": "toggle", "provider": provider.pk})
        provider.refresh_from_db()
        self.assertEqual(provider.state[0], "Test mode: only you see it")
        # live needs live keys and the tick box; the old test no longer counts
        address = f"/dashboard/payments/{provider.pk}/"
        page = self.save(address, key_secret_key="", is_live="on", confirmed="on")
        self.assertContains(page, "Live mode needs a live secret key")
        provider.refresh_from_db()
        self.assertEqual((provider.is_live, bool(provider.problems), provider.keys["secret_key"]), (True, True, "sk_test_abc123"))
        self.web.on("GET", "/v1/account", {"country": "GB", "charges_enabled": True})
        self.save(address, key_secret_key="sk_live_1", is_live="on", confirmed="on")
        provider.refresh_from_db()
        self.assertEqual((provider.problems, provider.state[0]), ([], "On"))

    def test_password_is_needed_for_keys_and_live_mode_only(self):
        self.save(password="wrong")
        self.assertFalse(PaymentProvider.objects.filter(adapter="stripe").exists())
        self.save()
        address = f"/dashboard/payments/{PaymentProvider.objects.get(adapter='stripe').pk}/"
        self.save(address, key_secret_key="", password="", name="New name")
        self.assertTrue(PaymentProvider.objects.filter(name="New name").exists())
        self.assertContains(self.save(address, key_secret_key="", password="", is_live="on"), "Enter your current password")
        self.assertFalse(PaymentProvider.objects.get(adapter="stripe").is_live)

    def test_not_ready_cannot_be_switched_on(self):
        self.save(merchant_country="PK")
        provider = PaymentProvider.objects.get(adapter="stripe")
        self.assertContains(self.client.post("/dashboard/payments/", {"action": "toggle", "provider": provider.pk}, follow=True), "open merchant accounts in Pakistan")
        provider.refresh_from_db()
        self.assertFalse(provider.is_enabled)

    def test_every_provider_has_a_working_form(self):
        from apps.payments import gateways

        for g in gateways.every():
            page = self.client.get(f"/dashboard/payments/add/{g.key}/")
            self.assertEqual(page.status_code, 200)
            data = {"name": g.label, "reach": "only", "countries": ["PK"], "sort_order": 1, "merchant_country": "PK", "methods": [m.key for m in g.methods],
                    "currencies": ["GBP"] if g.takes_currency("GBP") else [], "password": self.PASSWORD, **{f"key_{k.name}": f"{k.name}-long-value" for k in g.keys}}
            self.client.post(f"/dashboard/payments/add/{g.key}/", data)
            provider = PaymentProvider.objects.filter(adapter=g.key).order_by("pk").last()
            self.assertEqual((provider.countries, provider.keys), (["PK"], {k.name: f"{k.name}-long-value" for k in g.keys}), g.key)
        self.assertEqual(PaymentProvider.objects.filter(code="cod-2").count(), 1)
        self.assertEqual(self.client.get("/dashboard/payments/add/easypaisa/").status_code, 404)
        self.assertContains(self.client.get("/dashboard/payments/"), "Easypaisa")

    def test_delete(self):
        self.save()
        provider = PaymentProvider.objects.get(adapter="stripe")
        order = Order.objects.create(full_name="A", email="a@x.test", phone="1", line1="1", city="L", postcode="1", total=5)
        Payment.objects.create(order=order, method="stripe", provider=provider, amount=5)
        self.assertContains(self.client.post("/dashboard/payments/", {"action": "delete", "provider": provider.pk}, follow=True), "can&#x27;t be deleted")
        Payment.objects.all().delete()
        self.client.post("/dashboard/payments/", {"action": "delete", "provider": provider.pk})
        self.assertFalse(PaymentProvider.objects.filter(pk=provider.pk).exists())

    def test_currencies(self):
        pkr = Currency.objects.get(code="PKR")
        self.client.post(f"/dashboard/payments/currencies/{pkr.pk}/", {"name": "Rupee", "symbol": "Rs ", "source": "manual", "rate": "365.5", "is_active": "on", "sort_order": 1})
        pkr.refresh_from_db()
        self.assertEqual((pkr.rate, pkr.is_fresh, pkr.rate_from), (Decimal("365.5"), True, "Set by you"))
        self.client.post(f"/dashboard/payments/currencies/{pkr.pk}/", {"name": "Rupee", "source": "auto", "is_active": "on", "sort_order": 1})
        pkr.refresh_from_db()
        self.assertEqual((pkr.rate, pkr.rate_from), (370, "ExchangeRate-API"))
        self.client.post("/dashboard/payments/currencies/add/", {"code": "KWD", "name": "x", "source": "manual", "rate": "1", "sort_order": 1})
        self.assertFalse(Currency.objects.filter(code="KWD").exists())
        self.assertContains(self.client.post("/dashboard/payments/", {"action": "rates"}, follow=True), "Exchange rates updated")
        gbp = Currency.objects.get(code="GBP")
        self.client.post(f"/dashboard/payments/currencies/{gbp.pk}/", {"name": "Pound", "symbol": "£", "sort_order": 0, "rate": "7"})
        self.assertEqual(Currency.objects.get(code="GBP").rate, 1)

    def test_only_the_owner(self):
        staff = shop_staff(get_user_model().objects.create_user("s", "s@x.test", "x", is_staff=True))
        self.client.force_login(staff)
        for address in ("/dashboard/payments/", "/dashboard/payments/add/stripe/", "/dashboard/payments/1/", "/dashboard/payments/currencies/1/", "/dashboard/payments/currencies/add/"):
            self.assertEqual((self.client.get(address).status_code, self.client.post(address).status_code), (403, 403), address)
        self.assertNotContains(self.client.get("/dashboard/"), "/dashboard/payments/")

    def test_policy_names_the_provider_pages(self):
        self.assertIn("form-action 'self' ", self.client.get("/").headers["Content-Security-Policy-Report-Only"])
        self.assertIn("https://checkout.stripe.com", self.client.get("/").headers["Content-Security-Policy-Report-Only"])

    def test_a_new_provider_is_one_class(self):
        """No change in checkout, dashboard, return page or webhook is needed for a new integration."""
        from apps.payments import gateways
        from apps.payments.gateways.base import Gateway, Go, Key, Method

        class New(Gateway):
            key, label = "newpay", "NewPay"
            keys = (Key("token", "Token"),)
            methods = (Method("x", "X"),)

            def start(self, provider, payment, urls):
                return Go("https://newpay.test/", "n1")
        gateways.every()
        with mock.patch.dict(gateways._all, {"newpay": New()}):
            self.assertContains(self.client.get("/dashboard/payments/"), "NewPay")
            ready("newpay")
            self.assertEqual([o.code for o in Options("Kenya", "", Decimal(10), AnonymousUser()).offers("GBP")], ["newpay", "cod"])
