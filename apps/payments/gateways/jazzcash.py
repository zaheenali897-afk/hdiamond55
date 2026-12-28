"""JazzCash page redirection. JazzCash's own guide could not be opened while this was written: field names and signature come
from several independent public integrations that agree. That is why one finished test payment is needed before live mode."""
import hashlib
import hmac
import json
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from .base import FAILED, PAID, WAITING, BadSignature, Gateway, GatewayError, Go, Key, Method, Result, call, minor

KARACHI = ZoneInfo("Asia/Karachi")
PENDING = ("124", "157", "210")  # the bank or the customer still has to finish


def sign(fields, salt):
    values = [str(fields[k]) for k in sorted(fields) if k.lower().startswith(("pp_", "ppmpf_")) and k != "pp_SecureHash" and str(fields[k] or "")]
    return hmac.new(salt.encode(), "&".join([salt, *values]).encode(), hashlib.sha256).hexdigest().upper()


class JazzCash(Gateway):
    key, label, order = "jazzcash", "JazzCash", 40
    about = "JazzCash wallets and cards for customers in Pakistan, in rupees. Needs a JazzCash merchant account in Pakistan."
    keys = (Key("merchant_id", "Merchant ID", secret=False), Key("password", "Password"),
            Key("salt", "Integrity salt", "Also called hash key."))
    methods = (Method("wallet", "JazzCash wallet", "fa-solid fa-mobile-screen"), Method("card", "Debit or credit card"))
    merchant_countries = customer_countries = frozenset({"PK"})
    currencies = frozenset({"PKR"})
    settlement = ("Paid out in rupees to your account in Pakistan. JazzCash's own method sends your merchant password (not the integrity salt) "
                  "through the customer's browser.")
    source = "https://sandbox.jazzcash.com.pk"
    webhook_help = "Give this address to JazzCash as your IPN address."
    defaults = {"name": "JazzCash", "description": "You pay on JazzCash's secure page.", "currencies": ["PKR"]}
    hosts = ("https://payments.jazzcash.com.pk", "https://sandbox.jazzcash.com.pk")
    needs_trial = True

    @staticmethod
    def _base(provider):
        return "https://payments.jazzcash.com.pk" if provider.is_live else "https://sandbox.jazzcash.com.pk"

    def test(self, provider):
        """There is no known call that only checks the keys, so only their form is checked. The test payment does the rest."""
        if len(provider.keys.get("salt", "")) < 8:
            raise GatewayError("The integrity salt looks too short.")

    def start(self, provider, payment, urls):
        now = datetime.now(KARACHI)
        methods = {m.key for m in provider.active_methods}
        reference = f"T{now:%y%m%d%H%M%S}{payment.pk % 1000000:06d}"
        fields = {
            "pp_Version": "1.1", "pp_TxnType": {"wallet": "MWALLET", "card": "MPAY"}.get(next(iter(methods)), "") if len(methods) == 1 else "",
            "pp_Language": "EN", "pp_MerchantID": provider.keys.get("merchant_id", ""), "pp_SubMerchantID": "",
            "pp_Password": provider.keys.get("password", ""), "pp_BankID": "", "pp_ProductID": "", "pp_TxnRefNo": reference,
            "pp_Amount": str(minor(payment.charge_amount)), "pp_TxnCurrency": "PKR", "pp_TxnDateTime": f"{now:%Y%m%d%H%M%S}",
            "pp_BillReference": payment.order.number, "pp_Description": f"Order {payment.order.number}",
            "pp_TxnExpiryDateTime": f"{now + timedelta(minutes=45):%Y%m%d%H%M%S}", "pp_ReturnURL": urls["return"],
            "ppmpf_1": "", "ppmpf_2": "", "ppmpf_3": "", "ppmpf_4": "", "ppmpf_5": ""}
        fields["pp_SecureHash"] = sign(fields, provider.keys.get("salt", ""))
        return Go(f"{self._base(provider)}/CustomerPortal/transactionmanagement/merchantform/", reference, fields)

    def check(self, provider, payment, data=None):
        """Only a message signed with the salt counts as paid. The status question is used to learn that something needs a look."""
        data = {k: str(v) for k, v in (data or {}).items() if v is not None}
        if data.get("pp_SecureHash"):
            given = data["pp_SecureHash"].upper().encode()
            if (any("&" in v for v in data.values()) or not hmac.compare_digest(sign(data, provider.keys.get("salt", "")).encode(), given)
                    or data.get("pp_TxnRefNo") != payment.provider_reference
                    or data.get("pp_MerchantID", provider.keys.get("merchant_id")) != provider.keys.get("merchant_id")):
                raise BadSignature("The message from JazzCash isn't genuine.")
            code = data.get("pp_ResponseCode", "")
            if code in ("000", "121"):
                try:
                    amount = Decimal(data.get("pp_Amount", "")).scaleb(-2)
                except InvalidOperation:
                    amount = None
                return Result(PAID, data.get("pp_RetreivalReferenceNo") or payment.provider_reference, amount, data.get("pp_TxnCurrency", "PKR"))
            return Result(WAITING, note="JazzCash is still waiting for the money") if code in PENDING else Result(
                FAILED, note=f"JazzCash answered {code[:10]}")
        fields = {"pp_Version": "1.1", "pp_TxnRefNo": payment.provider_reference, "pp_MerchantID": provider.keys.get("merchant_id", ""),
                  "pp_Password": provider.keys.get("password", "")}
        answer = call("POST", f"{self._base(provider)}/ApplicationAPI/API/PaymentInquiry/Inquire", name="JazzCash",
                      as_json={**fields, "pp_SecureHash": sign(fields, provider.keys.get("salt", ""))})
        if str(answer.get("pp_PaymentResponseCode", "")) in ("000", "121") or answer.get("pp_Status") == "Completed":
            return Result(PAID, note="JazzCash says this is paid, but its signed message didn't arrive")  # no amount: staff look at it
        return Result(WAITING)

    def webhook(self, provider, request):
        data = json.loads(request.body) if "json" in request.content_type else request.POST.dict()
        if not data.get("pp_SecureHash"):
            raise BadSignature
        return data.get("pp_TxnRefNo"), data
