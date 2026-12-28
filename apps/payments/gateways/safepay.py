"""Safepay hosted checkout. Written from Safepay's own libraries (github.com/getsafepay)."""
import hashlib
import hmac
import json
from decimal import Decimal
from urllib.parse import quote, urlencode

from .base import FAILED, PAID, WAITING, BadSignature, Gateway, GatewayError, Go, Key, Method, Result, call, minor


class Safepay(Gateway):
    key, label, order = "safepay", "Safepay", 30
    about = "Visa and Mastercard for businesses registered in Pakistan, on Safepay's secure page."
    keys = (
        Key("api_key", "API key", "Starts with sec_. Safepay Dashboard › Developers › API.", secret=False),
        Key("secret_key", "Secret key"),
        Key("webhook_secret", "Webhook shared secret", "Without it, a payment is only noticed when the customer comes back to your website.",
            required=False),
    )
    methods = (Method("visa", "Visa", "fa-brands fa-cc-visa"), Method("mastercard", "Mastercard", "fa-brands fa-cc-mastercard"))
    merchant_countries = frozenset({"PK"})
    not_customers = frozenset({"CU", "IR", "KP", "SY"})
    currencies = frozenset({"PKR", "USD", "GBP", "AED", "EUR", "CAD", "SAR"})  # Safepay's own WooCommerce plugin
    settlement = "Ask Safepay which currencies and foreign cards your account may accept, and in which currency you are paid out."
    source = "https://github.com/getsafepay/safepay-checkout-woocommerce"
    webhook_help = "Safepay Dashboard › Developers › Endpoints. Events: payment.succeeded and payment.failed."
    defaults = {"name": "Card (Visa, Mastercard)", "description": "You pay on Safepay's secure page."}
    hosts = ("https://getsafepay.com", "https://sandbox.api.getsafepay.com")

    def _call(self, provider, method, path, body=None):
        base = "https://api.getsafepay.com" if provider.is_live else "https://sandbox.api.getsafepay.com"
        try:
            return call(method, base + path, as_json=body, name="Safepay",
                        headers={"X-SFPY-MERCHANT-SECRET": provider.keys.get("secret_key", "")}).get("data")
        except GatewayError as error:
            if error.status in (401, 403):
                raise GatewayError(f"Safepay doesn't accept these keys. Are they the {'live' if provider.is_live else 'sandbox'} keys?") from None
            raise

    def _pass(self, provider):
        token = self._call(provider, "POST", "/client/passport/v1/token")
        if not isinstance(token, str) or not token:
            raise GatewayError("Safepay sent an answer that can't be read.")
        return token

    def test(self, provider):
        self._pass(provider)

    def start(self, provider, payment, urls):
        answer = self._call(provider, "POST", "/order/payments/v3/", {
            "merchant_api_key": provider.keys.get("api_key", ""), "intent": "CYBERSOURCE", "mode": "payment", "entry_mode": "raw",
            "currency": payment.currency, "amount": minor(payment.charge_amount), "include_fees": False,
            "metadata": {"order_id": payment.token}})
        tracker = answer.get("tracker") if isinstance(answer, dict) else None
        reference = tracker.get("token") if isinstance(tracker, dict) else ""
        if not reference:
            raise GatewayError("Safepay sent an answer that can't be read.")
        base = "https://getsafepay.com" if provider.is_live else "https://sandbox.api.getsafepay.com"
        return Go(f"{base}/embedded/?" + urlencode({
            "tbt": self._pass(provider), "tracker": reference, "environment": "production" if provider.is_live else "sandbox",
            "source": "hosted", "redirect_url": urls["return"], "cancel_url": urls["cancel"], "order_id": payment.order.number}), reference)

    def check(self, provider, payment, data=None):
        answer = self._call(provider, "GET", f"/reporter/api/v1/payments/{quote(payment.provider_reference, safe='')}")
        tracker = answer.get("tracker") if isinstance(answer, dict) else None
        if not isinstance(tracker, dict) or tracker.get("token", payment.provider_reference) != payment.provider_reference:
            raise GatewayError("Safepay sent an answer that can't be read.")
        if tracker.get("state") != "TRACKER_ENDED":
            return Result(FAILED, note="Stopped at Safepay") if tracker.get("state") in ("TRACKER_CANCELLED", "TRACKER_EXPIRED") else Result(WAITING)
        quoted = (tracker.get("purchase_totals") or {}).get("quote_amount") or {}
        amount = quoted.get("amount")
        return Result(PAID, payment.provider_reference, Decimal(amount).scaleb(-2) if isinstance(amount, int) else None, quoted.get("currency", ""))

    def webhook(self, provider, request):
        secret, given = provider.keys.get("webhook_secret", ""), request.headers.get("X-SFPY-SIGNATURE", "").strip().lower()
        if not secret or not given:
            raise BadSignature
        event = json.loads(request.body)
        for signed in (request.body, json.dumps(event, separators=(",", ":")).encode()):
            if hmac.compare_digest(hmac.new(secret.encode(), signed, hashlib.sha512).hexdigest().encode(), given.encode()):
                return (event.get("data") or {}).get("tracker"), None
        raise BadSignature
