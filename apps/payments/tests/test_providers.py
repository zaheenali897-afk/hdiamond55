"""What is sent to each provider, and what its answers mean."""
import hashlib
import hmac
import json
import time
from decimal import Decimal
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from django.test import RequestFactory, TestCase

from apps.orders.models import Order, Payment
from apps.payments.gateways.base import FAILED, PAID, WAITING, BadSignature, GatewayError
from apps.payments.gateways.jazzcash import sign

from .test_rules import ready
from .web import Web

URLS = {"return": "https://shop.test/r/", "cancel": "https://shop.test/r/?stopped=1"}


class ProviderTests(TestCase):
    def setUp(self):
        self.web = Web()
        self.web.__enter__()
        self.addCleanup(self.web.__exit__)
        self.order = Order.objects.create(full_name="Ann", email="ann@x.test", phone="1", line1="1", city="L", postcode="1", country="United States", total=1000)

    def pay(self, adapter, currency="USD", amount="1300.00", merchant="GB", currencies=("GBP", "USD"), **more):
        self.provider = ready(adapter, merchant, currencies, **more)
        self.gateway = self.provider.gateway
        self.payment = Payment.objects.create(order=self.order, method=self.provider.code, provider=self.provider, amount=1000, token="tok-1",
                                              currency=currency, charge_amount=Decimal(amount), provider_reference="ref_1")

    def check(self, data=None):
        return self.gateway.check(self.provider, self.payment, data)

    # ---- Stripe
    def test_stripe_start(self):
        self.pay("stripe", methods=["visa", "mastercard", "apple"])
        self.web.on("POST", "checkout/sessions", {"id": "cs_1", "url": "https://checkout.stripe.com/c/1"})
        go = self.gateway.start(self.provider, self.payment, URLS)
        self.assertEqual((go.url, go.reference), ("https://checkout.stripe.com/c/1", "cs_1"))
        _, url, body, headers = self.web.sent[0]
        sent = {k: v[0] for k, v in parse_qs(body).items()}
        self.assertEqual(sent["line_items[0][price_data][unit_amount]"], "130000")
        self.assertEqual(sent["line_items[0][price_data][currency]"], "usd")
        self.assertEqual(sent["adaptive_pricing[enabled]"], "false")
        self.assertEqual({v for k, v in sent.items() if "brands_blocked" in k}, {"american_express", "discover_global_network"})
        self.assertTrue(1800 < int(sent["expires_at"]) - time.time() < 3600)
        self.assertEqual((headers["authorization"], headers["idempotency-key"]), ("Bearer secret_key-value", "tok-1"))

    def test_stripe_whole_unit_currencies(self):
        for currency, amount, sent, back in (("JPY", "5000", "5000", "5000"), ("HUF", "5000", "500000", "5000")):
            Payment.objects.all().delete()
            self.pay("stripe", currency, amount)
            self.web.on("POST", "checkout/sessions", {"id": "cs", "url": "https://checkout.stripe.com/"})
            self.gateway.start(self.provider, self.payment, URLS)
            self.assertIn(f"unit_amount%5D={sent}&", self.web.sent[-1][2])
            self.web.on("GET", "checkout/sessions/ref_1", {"id": "ref_1", "client_reference_id": "tok-1", "payment_status": "paid", "amount_total": int(sent), "currency": currency.lower()})
            self.assertEqual(self.check().amount, Decimal(back))

    def test_stripe_answers(self):
        self.pay("stripe")
        base = {"id": "ref_1", "client_reference_id": "tok-1", "amount_total": 130000, "currency": "usd", "payment_intent": "pi_1"}
        for extra, state in (({"payment_status": "paid", "status": "complete"}, PAID), ({"payment_status": "unpaid", "status": "open"}, WAITING),
                             ({"payment_status": "unpaid", "status": "expired"}, FAILED)):
            self.web.on("GET", "checkout/sessions/ref_1", {**base, **extra})
            self.assertEqual(self.check().state, state)
        self.web.on("GET", "checkout/sessions/ref_1", {**base, "payment_status": "paid"})
        self.assertEqual((self.check().amount, self.check().currency, self.check().reference), (Decimal(1300), "USD", "pi_1"))
        self.web.on("GET", "checkout/sessions/ref_1", {**base, "payment_status": "paid", "client_reference_id": "other"})
        with self.assertRaises(GatewayError):
            self.check()

    def test_stripe_test_button(self):
        self.pay("stripe", is_live=False)
        with self.assertRaisesMessage(GatewayError, "sk_test_"):
            self.gateway.test(self.provider)
        self.provider.set_keys({"secret_key": "sk_test_1"})
        self.web.on("GET", "/v1/account", {"country": "AE"}).on("GET", "country_specs/GB", {"supported_payment_currencies": ["gbp", "usd"]})
        with self.assertRaisesMessage(GatewayError, "registered in AE"):
            self.gateway.test(self.provider)
        self.web.on("GET", "/v1/account", {"country": "GB"})
        self.assertEqual(self.gateway.test(self.provider), {"currencies": ["GBP", "USD"]})
        self.web.on("GET", "/v1/account", {"error": {"message": "Invalid API Key provided: sk_test_1"}}, status=401)
        with self.assertRaises(GatewayError) as caught:
            self.gateway.test(self.provider)
        self.assertNotIn("sk_test_1", str(caught.exception))

    def request(self, body, content_type="application/json", **headers):
        return RequestFactory().post("/", body, content_type=content_type, headers=headers)

    def test_stripe_signature(self):
        self.pay("stripe")
        body = json.dumps({"data": {"object": {"object": "checkout.session", "id": "cs_9"}}})

        def signature(secret="webhook_secret-value", age=0, text=body):
            stamp = int(time.time()) - age
            return f"t={stamp},v1={hmac.new(secret.encode(), f'{stamp}.{text}'.encode(), hashlib.sha256).hexdigest()}"
        self.assertEqual(self.gateway.webhook(self.provider, self.request(body, **{"Stripe-Signature": signature()})), ("cs_9", None))
        for bad in ("", "t=1", "t=x,v1=é", signature("other"), signature(age=400), signature(text="{}")):
            with self.assertRaises(BadSignature, msg=bad):
                self.gateway.webhook(self.provider, self.request(body, **{"Stripe-Signature": bad}))
        self.provider.set_keys({"secret_key": "x"})
        with self.assertRaises(BadSignature):  # no secret saved: nothing is accepted, not even an empty signature key
            self.gateway.webhook(self.provider, self.request(body, **{"Stripe-Signature": signature("")}))

    # ---- PayPal
    def paypal(self, status, captures=None, value="1300.00"):
        unit = {"custom_id": "tok-1"}
        if captures:
            unit["payments"] = {"captures": [{"id": "CAP1", "status": captures, "amount": {"value": value, "currency_code": "USD"}}]}
        return {"id": "ref_1", "status": status, "purchase_units": [unit]}

    def test_paypal(self):
        self.pay("paypal", is_live=False)
        self.web.on("POST", "oauth2/token", {"access_token": "A"})
        self.web.on("POST", "v2/checkout/orders", {"id": "PP1", "links": [{"rel": "payer-action", "href": "https://www.sandbox.paypal.com/x"}]})
        self.assertEqual(self.gateway.start(self.provider, self.payment, URLS).reference, "PP1")
        sent = json.loads(self.web.bodies("POST", "v2/checkout/orders")[0])
        self.assertEqual(sent["purchase_units"][0]["amount"], {"currency_code": "USD", "value": "1300.00"})
        self.assertTrue(all("api-m.sandbox.paypal.com" in url for _, url, *_ in self.web.sent))
        # approved -> we take the money, once
        self.web.on("GET", "orders/ref_1", self.paypal("APPROVED")).on("POST", "orders/ref_1/capture", self.paypal("COMPLETED", "COMPLETED"))
        result = self.check()
        self.assertEqual((result.state, result.amount, result.currency, result.reference), (PAID, Decimal(1300), "USD", "CAP1"))
        self.web.on("POST", "orders/ref_1/capture", {"details": [{"issue": "INSTRUMENT_DECLINED"}]}, status=422)
        self.assertEqual(self.check().state, FAILED)
        self.web.on("GET", "orders/ref_1", self.paypal("COMPLETED", "PENDING"))
        self.assertEqual(self.check().state, WAITING)
        self.web.on("GET", "orders/ref_1", status=404)
        self.assertEqual(self.check().state, FAILED)

    def test_paypal_never_takes_money_for_a_cancelled_order(self):
        self.pay("paypal")
        Order.objects.update(status="cancelled")
        self.web.on("POST", "oauth2/token", {"access_token": "A"}).on("GET", "orders/ref_1", self.paypal("APPROVED"))
        self.assertEqual(self.check().state, WAITING)
        self.assertEqual(self.web.bodies("POST", "capture"), [])
        self.assertTrue(self.gateway.cancel(self.provider, self.payment))

    def test_paypal_webhook(self):
        self.pay("paypal")
        self.web.on("POST", "oauth2/token", {"access_token": "A"}).on("POST", "verify-webhook-signature", {"verification_status": "SUCCESS"})
        headers = {f"Paypal-{h}": "x" for h in ("Auth-Algo", "Cert-Url", "Transmission-Id", "Transmission-Sig", "Transmission-Time")}
        event = json.dumps({"event_type": "PAYMENT.CAPTURE.COMPLETED", "resource": {"supplementary_data": {"related_ids": {"order_id": "PP7"}}}})
        self.assertEqual(self.gateway.webhook(self.provider, self.request(event, **headers)), ("PP7", None))
        with self.assertRaises(BadSignature):
            self.gateway.webhook(self.provider, self.request(event))
        self.web.on("POST", "verify-webhook-signature", {"verification_status": "FAILURE"})
        with self.assertRaises(BadSignature):
            self.gateway.webhook(self.provider, self.request(event, **headers))

    def test_paypal_home_only_currencies(self):
        self.pay("paypal", currencies=["GBP", "BRL"])
        self.assertEqual(self.provider.charges, {"GBP"})
        self.provider.merchant_country = "BR"
        self.assertEqual(self.provider.charges, {"GBP", "BRL"})

    # ---- Safepay
    def test_safepay(self):
        self.pay("safepay", "PKR", "370000.00", "PK", ["PKR", "USD"])
        self.web.on("POST", "/order/payments/v3/", {"data": {"tracker": {"token": "track_1"}}}).on("POST", "/passport/v1/token", {"data": "TBT"})
        go = self.gateway.start(self.provider, self.payment, URLS)
        query = parse_qs(urlsplit(go.url).query)
        self.assertEqual((go.reference, query["tracker"], query["tbt"], query["environment"]), ("track_1", ["track_1"], ["TBT"], ["production"]))
        self.assertEqual(json.loads(self.web.sent[0][2])["amount"], 37000000)
        tracker = {"token": "ref_1", "state": "TRACKER_ENDED", "purchase_totals": {"quote_amount": {"amount": 37000000, "currency": "PKR"}}}
        self.web.on("GET", "payments/ref_1", {"data": {"tracker": tracker}})
        self.assertEqual((self.check().state, self.check().amount, self.check().currency), (PAID, Decimal(370000), "PKR"))
        self.web.on("GET", "payments/ref_1", {"data": {"tracker": {**tracker, "state": "TRACKER_STARTED"}}})
        self.assertEqual(self.check().state, WAITING)
        body = json.dumps({"data": {"tracker": "track_1"}})
        good = hmac.new(b"webhook_secret-value", body.encode(), hashlib.sha512).hexdigest()
        self.assertEqual(self.gateway.webhook(self.provider, self.request(body, **{"X-SFPY-SIGNATURE": good}))[0], "track_1")
        with self.assertRaises(BadSignature):
            self.gateway.webhook(self.provider, self.request(body, **{"X-SFPY-SIGNATURE": "0" * 128}))

    # ---- JazzCash
    def test_jazzcash(self):
        self.pay("jazzcash", "PKR", "370000.00", "PK", ["PKR"])
        go = self.gateway.start(self.provider, self.payment, URLS)
        self.assertEqual((go.form["pp_Amount"], go.form["pp_ReturnURL"], go.reference), ("37000000", URLS["return"], go.form["pp_TxnRefNo"]))
        self.assertLessEqual(len(go.reference), 20)
        self.assertNotIn("salt-value", str(go))
        self.assertEqual(go.form["pp_SecureHash"], sign(go.form, "salt-value"))

        def back(**change):
            fields = {"pp_ResponseCode": "000", "pp_TxnRefNo": "ref_1", "pp_Amount": "37000000", "pp_TxnCurrency": "PKR", "pp_MerchantID": "merchant_id-value",
                      "pp_BankID": "", **change}
            return {**fields, "pp_SecureHash": sign(fields, "salt-value")}
        result = self.check(back())
        self.assertEqual((result.state, result.amount), (PAID, Decimal(370000)))
        self.assertEqual(self.check(back(pp_ResponseCode="124")).state, WAITING)
        self.assertEqual(self.check(back(pp_ResponseCode="199")).state, FAILED)
        for bad in ({**back(pp_ResponseCode="199"), "pp_ResponseCode": "000"}, {**back(), "pp_Amount": "1"}, back(pp_TxnRefNo="other"),
                    back(pp_MerchantID="other"), back(pp_BillReference="a&b")):
            with self.assertRaises(BadSignature):
                self.check(bad)

    def test_jazzcash_status_question_alone_never_marks_paid(self):
        self.pay("jazzcash", "PKR", "370000.00", "PK", ["PKR"])
        self.web.on("POST", "PaymentInquiry/Inquire", {"pp_ResponseCode": "000", "pp_PaymentResponseCode": "121"})
        self.assertIsNone(self.check().amount)  # settle() asks a person to look
        self.web.on("POST", "PaymentInquiry/Inquire", {"pp_ResponseCode": "000", "pp_PaymentResponseCode": "157"})
        self.assertEqual(self.check().state, WAITING)

    def test_known_jazzcash_signature_rule(self):
        """salt & the values sorted by name, empty ones left out, HMAC-SHA256 with the salt."""
        expected = hmac.new(b"s4lt", b"s4lt&100&T1", hashlib.sha256).hexdigest().upper()
        self.assertEqual(sign({"pp_TxnRefNo": "T1", "pp_Amount": "100", "pp_BankID": "", "other": "x", "pp_SecureHash": "y"}, "s4lt"), expected)

    # ---- the connection itself
    def test_keys_never_follow_a_redirect_and_only_https(self):
        from apps.payments.gateways import base

        with self.assertRaises(GatewayError):
            base.call("GET", "http://shop.test/")
        self.assertIsNone(base._NoRedirect().redirect_request(mock.Mock(), None, 302, "", {}, "https://evil.test"))
        for answer in (b"<html>", b"[1]"):
            self.web.on("GET", "https://x.test", answer)
            with self.assertRaises(GatewayError):
                base.call("GET", "https://x.test/")
