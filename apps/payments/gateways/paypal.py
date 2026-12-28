"""PayPal Checkout (Orders v2). Written from PayPal's public API description
(github.com/paypal/paypal-rest-api-specifications)."""
import base64
import json
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

from .base import FAILED, PAID, WAITING, BadSignature, Gateway, GatewayError, Go, Key, Method, Result, call

ONLY_AT_HOME = {"BRL": "BR", "CNY": "CN", "MYR": "MY"}  # only between accounts of that country
SIGNED = {"auth_algo": "Paypal-Auth-Algo", "cert_url": "Paypal-Cert-Url", "transmission_id": "Paypal-Transmission-Id",
          "transmission_sig": "Paypal-Transmission-Sig", "transmission_time": "Paypal-Transmission-Time"}


class PayPal(Gateway):
    key, label, order = "paypal", "PayPal", 20
    about = "Customers pay with their PayPal account on PayPal's own page. PayPal may also offer them a card without an account; that depends on their country."
    keys = (
        Key("client_id", "Client ID", "developer.paypal.com › Apps & Credentials. Sandbox and Live have their own.", secret=False),
        Key("secret", "Secret"),
        Key("webhook_id", "Webhook ID", "Shown after adding the webhook. Without it, a payment is only noticed when the customer comes back "
            "to your website.", secret=False, required=False),
    )
    methods = (Method("paypal", "PayPal", "fa-brands fa-cc-paypal"),)
    not_merchants = not_customers = frozenset({"PK", "BD", "GH", "LB", "CU", "IR", "KP", "SY"})
    currencies = frozenset("AUD BRL CAD CNY CZK DKK EUR HKD HUF ILS JPY MYR MXN TWD NZD NOK PHP PLN GBP SGD SEK CHF THB USD".split())
    settlement = ("The money arrives in your PayPal balance. Where you can withdraw it to, and the fee for converting it, depends on the "
                  "country of your PayPal business account.")
    source = "https://developer.paypal.com/api/codes/country-region/"
    webhook_help = "developer.paypal.com › your app › Add webhook. Events: Checkout order approved, Payment capture completed."
    defaults = {"name": "PayPal", "description": "You pay on PayPal's secure page."}
    hosts = ("https://www.paypal.com", "https://www.sandbox.paypal.com")

    def takes_currency(self, code, merchant_country=""):
        return code in self.currencies and ONLY_AT_HOME.get(code, merchant_country) == merchant_country

    @staticmethod
    def _api(provider):
        return "https://api-m.paypal.com" if provider.is_live else "https://api-m.sandbox.paypal.com"

    def _login(self, provider):
        pair = f"{provider.keys.get('client_id', '')}:{provider.keys.get('secret', '')}".encode()
        try:
            answer = call("POST", f"{self._api(provider)}/v1/oauth2/token", data=b"grant_type=client_credentials", name="PayPal", headers={
                "Authorization": f"Basic {base64.b64encode(pair).decode()}", "Content-Type": "application/x-www-form-urlencoded"})
        except GatewayError as error:
            if error.status == 401:
                raise GatewayError(f"PayPal doesn't accept these keys. Are they the {'Live' if provider.is_live else 'Sandbox'} keys?") from None
            raise
        return answer.get("access_token") or ""

    def _call(self, provider, method, path, body=None, once=""):
        headers = {"Authorization": f"Bearer {self._login(provider)}", "Prefer": "return=representation"}
        if once:
            headers["PayPal-Request-Id"] = once
        return call(method, f"{self._api(provider)}{path}", headers=headers, as_json=body, name="PayPal")

    def test(self, provider):
        if not self._login(provider):
            raise GatewayError("PayPal sent an answer that can't be read.")

    def start(self, provider, payment, urls):
        order = self._call(provider, "POST", "/v2/checkout/orders", {
            "intent": "CAPTURE",
            "purchase_units": [{"custom_id": payment.token, "invoice_id": f"{payment.order.number}-{payment.pk}",
                                "description": f"Order {payment.order.number}",
                                "amount": {"currency_code": payment.currency, "value": str(payment.charge_amount)}}],
            "payment_source": {"paypal": {"experience_context": {
                "return_url": urls["return"], "cancel_url": urls["cancel"], "user_action": "PAY_NOW", "shipping_preference": "NO_SHIPPING"}}},
        }, once=payment.token)
        url = next((x.get("href", "") for x in order.get("links") or [] if x.get("rel") in ("payer-action", "approve")), "")
        if not order.get("id") or not url.startswith("https://"):
            raise GatewayError("PayPal sent an answer that can't be read.")
        return Go(url, order["id"])

    @staticmethod
    def _result(order, payment):
        unit = (order.get("purchase_units") or [{}])[0]
        if unit.get("custom_id", payment.token) != payment.token:
            raise GatewayError("PayPal's answer belongs to another payment.")
        captures = (unit.get("payments") or {}).get("captures") or []
        for capture in captures:
            if capture.get("status") in ("COMPLETED", "PARTIALLY_REFUNDED", "REFUNDED"):
                amount = capture.get("amount") or {}
                try:
                    paid = Decimal(str(amount.get("value")))
                except InvalidOperation:
                    raise GatewayError("PayPal sent an answer that can't be read.") from None
                return Result(PAID, capture.get("id", ""), paid, amount.get("currency_code", ""))
        if any(c.get("status") == "PENDING" for c in captures):
            return Result(WAITING, note="PayPal is still checking this payment")
        if captures or order.get("status") == "VOIDED":
            return Result(FAILED, note="Declined by PayPal")
        return Result(WAITING)

    def check(self, provider, payment, data=None):
        path = f"/v2/checkout/orders/{quote(payment.provider_reference, safe='')}"
        try:
            order = self._call(provider, "GET", path)
            # The money only moves with this capture. A cancelled or already paid order is never captured.
            if order.get("status") == "APPROVED" and payment.may_be_taken:
                try:
                    order = self._call(provider, "POST", f"{path}/capture", {}, once=f"{payment.token}-take")
                except GatewayError as error:
                    if error.status != 422:
                        raise
                    problems = {d.get("issue") for d in error.details.get("details") or []}
                    if "ORDER_ALREADY_CAPTURED" not in problems:
                        return Result(FAILED, note="Declined by PayPal")
                    order = self._call(provider, "GET", path)
        except GatewayError as error:
            if error.status == 404:  # PayPal forgets unfinished payments after some hours
                return Result(FAILED, note="Not paid in time")
            raise
        return self._result(order, payment)

    def cancel(self, provider, payment):
        """Nothing to stop: without our capture no money moves."""
        return self._result(self._call(provider, "GET", f"/v2/checkout/orders/{quote(payment.provider_reference, safe='')}"), payment).state != PAID

    def webhook(self, provider, request):
        event, signed = json.loads(request.body), {k: request.headers.get(h, "") for k, h in SIGNED.items()}
        if not provider.keys.get("webhook_id") or not all(signed.values()):
            raise BadSignature
        answer = self._call(provider, "POST", "/v1/notifications/verify-webhook-signature",
                            {**signed, "webhook_id": provider.keys["webhook_id"], "webhook_event": event})
        if answer.get("verification_status") != "SUCCESS":
            raise BadSignature
        thing = event.get("resource") or {}
        if str(event.get("event_type", "")).startswith("CHECKOUT.ORDER."):
            return thing.get("id"), None
        reference = ((thing.get("supplementary_data") or {}).get("related_ids") or {}).get("order_id") or thing.get("custom_id")
        return (reference, None) if reference else None
