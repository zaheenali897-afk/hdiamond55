"""Ways to pay without a provider: the owner records the money when it arrives (Dashboard › Orders)."""
from .base import Gateway, Key


class CashOnDelivery(Gateway):
    key, label, order, online = "cod", "Cash on Delivery", 90, False
    about = "The customer pays in pounds when the order is delivered or collected. Choose the countries you really deliver to with cash."
    currencies = frozenset({"GBP"})
    waiting = "Awaiting cash on delivery"
    defaults = {"description": "Pay when your order is delivered or collected. We'll call to confirm."}


class BankTransfer(Gateway):
    key, label, order, online = "bank-transfer", "Bank transfer", 80, False
    about = ("For bank transfers and any other way to pay that you handle yourself, in any country. The customer sees your "
             "instructions after ordering and in the email.")
    keys = (Key("instructions", "Payment instructions", "Shown to the customer, e.g. account name, IBAN, SWIFT/BIC. The order number and the "
                "exact amount are added.", secret=False, long=True),)
    waiting = "Awaiting bank transfer"
    defaults = {"description": "Transfer the amount to our bank account. We prepare your order when it has arrived."}
