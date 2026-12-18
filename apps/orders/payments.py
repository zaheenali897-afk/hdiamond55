"""
Payment methods ("gateways") live here so new ones can be added without touching checkout.

To add a real card gateway later (Stripe, Worldpay…):
1. Subclass PaymentGateway, set code/label, and implement `start(order, request)` to redirect
   the customer to the provider.
2. Confirm the payment ONLY from the provider's verified webhook/callback, then create a
   Payment(status=SUCCEEDED, transaction_reference=<provider id>) and set order.payment_status = PAID.
3. Put API keys in .env, never in code. Never store card numbers or CVV.
4. Add the class to GATEWAYS.
"""
from django.urls import reverse


class PaymentGateway:
    code = ""
    label = ""
    description = ""
    enabled = True

    def start(self, order, request):
        """Return the URL the customer goes to after placing the order."""
        raise NotImplementedError


class CashOnDelivery(PaymentGateway):
    code = "cod"
    label = "Cash on Delivery"
    description = "Pay when your order is delivered or collected. We'll call to confirm."

    def start(self, order, request):
        from .models import Payment

        Payment.objects.create(order=order, method=self.code, amount=order.total, status=Payment.Status.PENDING,
                               note="Awaiting cash on delivery")
        return reverse("orders:confirmation", kwargs={"number": order.number})


GATEWAYS = [CashOnDelivery()]


def enabled_gateways():
    return [g for g in GATEWAYS if g.enabled]


def get_gateway(code):
    return next((g for g in GATEWAYS if g.code == code), None)
