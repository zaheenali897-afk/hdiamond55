"""The payment part of the checkout: currency, way to pay and the amount the customer has seen."""
from .countries import NAMES


class PaymentChoice:
    """`options` says what is possible; `data` is what was chosen. Not a Django form, because the choices depend on the address."""

    def __init__(self, options, data):
        self.options, self.data = options, data
        self.currency = options.currency(data.get("currency", ""))
        self.offers = options.offers(self.currency.code) if self.currency else []
        self.offer = next((o for o in self.offers if o.code == data.get("payment_method")), None)
        self.error = ""

    @property
    def selected(self):
        return self.offer or (self.offers[0] if self.offers else None)

    @property
    def quote(self):
        """The amount on the page. It comes back with the order; another amount is never charged without showing it first."""
        return f"{self.currency.code} {self.offers[0].amount}" if self.offers else ""

    @property
    def pay_text(self):
        return self.currency.text(self.offers[0].amount) if self.offers else ""

    @property
    def country_name(self):
        return NAMES.get(self.options.billing if self.options.billing != self.options.country else self.options.country, "")

    def is_valid(self):
        wanted = self.data.get("currency") or "GBP"
        if not self.offers:
            self.error = "We can't take an online payment for this order. Please contact us and we'll help you to order."
        elif self.currency.code != wanted:
            self.error = f"{wanted[:3]} isn't available for your country, so the price is now shown in {self.currency.code}. Please check it and order again."
        elif self.offer is None:
            self.error = "Please choose a way to pay. The list has changed for your country or currency."
        elif self.data.get("quote", self.quote if self.currency.is_base else "") != self.quote:
            self.error = f"The amount has changed. You now pay {self.pay_text}. Please check it and order again."
        return not self.error
