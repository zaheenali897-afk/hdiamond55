"""Stripe Checkout: cards, Apple Pay and Google Pay on Stripe's own page. Written from Stripe's public API description
(github.com/stripe/openapi) and its official Python library."""
import hashlib
import hmac
import json
import time
from datetime import timedelta
from decimal import Decimal
from urllib.parse import quote, urlencode

from django.utils import timezone

from .base import FAILED, PAID, WAITING, BadSignature, Gateway, GatewayError, Go, Key, Method, Result, call, minor

API = "https://api.stripe.com/v1/"
VERSION = "2025-09-30.clover"  # fixed, so a change at Stripe never changes this website by itself
WHOLE = frozenset("BIF CLP DJF GNF JPY KMF KRW MGA PYG RWF VND VUV XAF XOF XPF".split())  # sent without cents
EEA = frozenset("AT BE BG HR CY CZ DK EE FI FR DE GR HU IS IE IT LV LI LT LU MT NL NO PL PT RO SK SI ES SE".split())
BRANDS = {"visa": "visa", "mastercard": "mastercard", "amex": "american_express", "discover": "discover_global_network"}


def places(currency):
    return 0 if currency in WHOLE else 2


class Stripe(Gateway):
    key, label, order = "stripe", "Stripe", 10
    about = "Cards, Apple Pay and Google Pay on Stripe's secure page, for customers almost everywhere."
    keys = (
        Key("secret_key", "Secret key", "Starts with sk_test_ or rk_test_ (test) or sk_live_ or rk_live_ (live). Stripe Dashboard › Developers › API keys."),
        Key("webhook_secret", "Webhook signing secret", "Starts with whsec_. Without it, a payment is only noticed when the customer comes back "
            "to your website.", required=False),
    )
    methods = (
        Method("visa", "Visa", "fa-brands fa-cc-visa"),
        Method("mastercard", "Mastercard", "fa-brands fa-cc-mastercard"),
        # Amex: cautious list of currencies it isn't offered in.
        Method("amex", "American Express", "fa-brands fa-cc-amex", not_currencies=frozenset("BRL CLP CZK HUF INR LAK MUR XOF XPF".split())),
        Method("discover", "Discover & Diners Club", "fa-brands fa-cc-discover", merchants=EEA | {"US", "CA", "GB", "JP"}),
        Method("apple", "Apple Pay", "fa-brands fa-cc-apple-pay", note="On Apple devices", device="apple"),
        Method("google", "Google Pay", "fa-brands fa-google-pay", note="Where your browser supports it"),
    )
    merchant_countries = EEA - {"IS"} | frozenset("AU BR CA CH GB GI HK JP MX MY NZ SG TH AE US".split())
    not_customers = frozenset({"CU", "IR", "KP", "SY"})
    settlement = ("Stripe pays out to a bank account in your business's own country. Currencies you don't have a bank account for are "
                  "converted by Stripe, for a fee.")
    source = "https://stripe.com/global"
    webhook_help = "Stripe Dashboard › Developers › Webhooks › Add endpoint. Event: checkout.session.completed, checkout.session.expired."
    defaults = {"name": "Card, Apple Pay or Google Pay", "description": "You pay on Stripe's secure page."}
    hosts = ("https://checkout.stripe.com",)

    def _call(self, provider, method, path, data=None, once=""):
        headers = {"Authorization": f"Bearer {provider.keys.get('secret_key', '')}", "Stripe-Version": VERSION}
        if once:
            headers["Idempotency-Key"] = once
        if data is not None:
            data, headers["Content-Type"] = urlencode(data).encode(), "application/x-www-form-urlencoded"
        try:
            return call(method, API + path, headers=headers, data=data, name="Stripe")
        except GatewayError as error:
            detail = error.details.get("error")
            if error.status == 401:
                raise GatewayError("Stripe doesn't accept the secret key.") from None
            if isinstance(detail, dict) and detail.get("code"):  # the code only: Stripe's message can repeat part of a key
                again = GatewayError(f"Stripe refused the request ({detail['code']}).")
                again.status, again.details = error.status, error.details
                raise again from None
            raise

    def test(self, provider):
        key = provider.keys.get("secret_key", "")
        if not key.startswith(("sk_live_", "rk_live_") if provider.is_live else ("sk_test_", "rk_test_")):
            raise GatewayError("Live mode needs a live secret key (sk_live_…)." if provider.is_live else
                               "Test mode needs a test secret key (sk_test_…).")
        account = self._call(provider, "GET", "account")
        country = str(account.get("country", ""))
        if country != provider.merchant_country:
            raise GatewayError(f"Stripe says this account is registered in {country or 'another country'}. Choose that country above.")
        if provider.is_live and not account.get("charges_enabled"):
            raise GatewayError("Stripe hasn't approved this account for payments yet. Finish the steps in your Stripe Dashboard.")
        limits = self._call(provider, "GET", f"country_specs/{country}")
        currencies = [c.upper() for c in limits.get("supported_payment_currencies") or []]
        return {"currencies": currencies} if currencies else {}

    def start(self, provider, payment, urls):
        chosen = {m.key for m in provider.active_methods if m.fits(provider, payment.order.billing_code, payment.currency)}
        data = [
            ("mode", "payment"), ("payment_method_types[0]", "card"), ("line_items[0][quantity]", 1),
            ("line_items[0][price_data][currency]", payment.currency.lower()),
            ("line_items[0][price_data][unit_amount]", minor(payment.charge_amount, places(payment.currency))),
            ("line_items[0][price_data][product_data][name]", f"Order {payment.order.number}"),
            ("adaptive_pricing[enabled]", "false"),  # the customer pays exactly the amount shown at checkout
            ("wallet_options[link][display]", "never"),
            ("client_reference_id", payment.token), ("customer_email", payment.order.email),
            ("payment_intent_data[description]", f"Order {payment.order.number}"),
            ("payment_intent_data[metadata][order]", payment.order.number),
            ("expires_at", int((timezone.now() + timedelta(minutes=45)).timestamp())),
            ("success_url", urls["return"]), ("cancel_url", urls["cancel"]),
        ]
        blocked = [brand for key, brand in BRANDS.items() if key not in chosen]
        if len(blocked) == len(BRANDS):  # only wallets chosen: they need the cards behind them
            blocked = []
        data += [(f"payment_method_options[card][restrictions][brands_blocked][{i}]", brand) for i, brand in enumerate(blocked)]
        session = self._call(provider, "POST", "checkout/sessions", data, once=payment.token)
        url = str(session.get("url") or "")
        if not session.get("id") or not url.startswith("https://"):
            raise GatewayError("Stripe sent an answer that can't be read.")
        return Go(url, session["id"])

    def check(self, provider, payment, data=None):
        session = self._call(provider, "GET", f"checkout/sessions/{quote(payment.provider_reference, safe='')}")
        if session.get("client_reference_id") != payment.token:
            raise GatewayError("Stripe's answer belongs to another payment.")
        if session.get("payment_status") == "paid":
            currency = str(session.get("currency", "")).upper()
            return Result(PAID, str(session.get("payment_intent") or session["id"]),
                          Decimal(session.get("amount_total") or 0).scaleb(-places(currency)), currency)
        return Result(FAILED, note="Not paid in time") if session.get("status") == "expired" else Result(WAITING)

    def cancel(self, provider, payment):
        session = self._call(provider, "POST", f"checkout/sessions/{quote(payment.provider_reference, safe='')}/expire", {})
        return session.get("status") == "expired"

    def webhook(self, provider, request):
        secret, header = provider.keys.get("webhook_secret", ""), request.headers.get("Stripe-Signature", "")
        parts = [p.partition("=")[::2] for p in header.split(",")]
        stamp = next((v for k, v in parts if k.strip() == "t"), "")
        if not secret or not stamp.isascii() or not stamp.isdigit() or abs(time.time() - int(stamp)) > 300:
            raise BadSignature
        expected = hmac.new(secret.encode(), stamp.encode() + b"." + request.body, hashlib.sha256).hexdigest()
        if not any(k.strip() == "v1" and hmac.compare_digest(v.encode(), expected.encode()) for k, v in parts):
            raise BadSignature
        thing = (json.loads(request.body).get("data") or {}).get("object") or {}
        return (thing["id"], None) if thing.get("object") == "checkout.session" else None
