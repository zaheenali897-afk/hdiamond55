"""From “Place order” to “Paid”.

An order is paid only when `settle` says so. It gets the provider's own answer, never the customer's word, compares amount
and currency, and does its work once, however often the return page and the webhook call it."""
import logging
import secrets
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone

from apps.orders.models import Coupon, Order, OrderNote, Payment

from .gateways.base import FAILED, PAID, GatewayError

log = logging.getLogger(__name__)
HOLD = timedelta(minutes=60)       # how long an unpaid online order keeps its items
HOLD_AT_MOST = timedelta(hours=6)  # also when the customer keeps trying
GRACE = timedelta(minutes=30)      # extra wait when the provider can't confirm that the payment page is closed
GIVE_UP = timedelta(hours=24)      # when the provider can't be asked at all
ASK_AGAIN = timedelta(minutes=15)
NOT_PAID = (Order.PaymentStatus.UNPAID, Order.PaymentStatus.FAILED)


class CannotStart(Exception):
    """The provider didn't open its payment page. The order stays, so the customer can choose another way."""


def _emails(order_id):
    from apps.orders.views import send_order_email, send_staff_order_email

    order = Order.objects.get(pk=order_id)
    send_order_email(order)
    send_staff_order_email(order)


def _tell_staff(order, text):
    """A note on the order and an email: money that needs a person."""
    from apps.website.emails import send_staff_email

    OrderNote.objects.create(order=order, text=text)
    transaction.on_commit(lambda: send_staff_email(f"Please check the payment of order {order.number}", f"{text}\n\nOpen it in Dashboard › Orders.\n"))


def start(request, order, offer):
    """Pay `order` with `offer` -> the response that takes the customer on."""
    provider, gateway = offer.provider, offer.provider.gateway
    now = timezone.now()
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if not order.can_be_paid:
            raise CannotStart
        payment = Payment.objects.create(
            order=order, method=provider.code, provider=provider, amount=order.total, status=Payment.Status.PENDING,
            token=secrets.token_urlsafe(24), currency=offer.currency.code, charge_amount=offer.amount,
            exchange_rate=None if offer.currency.is_base else offer.currency.rate,
            is_test=provider.is_online and not provider.is_live, note="" if provider.is_online else gateway.waiting)
        order.payment_method, order.payment_name = provider.code, provider.name
        order.payment_deadline = min(now + HOLD, max(order.created_at + HOLD_AT_MOST, now)) if provider.is_online else None
        order.save(update_fields=["payment_method", "payment_name", "payment_deadline", "updated_at"])
    if not provider.is_online:
        _emails(order.pk)
        return HttpResponseRedirect(reverse("orders:confirmation", args=[order.number]))
    back = request.build_absolute_uri(reverse("payments:return", args=[payment.token]))
    try:
        go = gateway.start(provider, payment, {"return": back, "cancel": f"{back}?stopped=1"})
    except GatewayError as error:
        log.error("Payment at %s didn't start: %s", provider.code, error)
        Payment.objects.filter(pk=payment.pk).update(status=Payment.Status.FAILED, note=f"Didn't start: {error}"[:250])
        raise CannotStart from error
    Payment.objects.filter(pk=payment.pk).update(provider_reference=go.reference[:200])
    if go.form:
        response = render(request, "payments/redirect.html", {"go": go, "provider": provider})
        response["Cache-Control"] = "no-store"
        return response
    return HttpResponseRedirect(go.url)


def settle(payment_id, result):
    """Write down the provider's answer. Returns the payment as it is now."""
    with transaction.atomic():
        order = Order.objects.select_for_update().get(payments__pk=payment_id)
        payment = Payment.objects.select_for_update(of=("self",)).select_related("provider").get(pk=payment_id)
        payment.order = order
        if payment.status in (Payment.Status.SUCCEEDED, Payment.Status.REFUNDED):
            return payment
        if result.state != PAID:
            if result.state == FAILED:
                payment.status = Payment.Status.FAILED
            if result.note or result.state == FAILED:
                payment.note = result.note[:250]
                payment.save(update_fields=["status", "note", "updated_at"])
            return payment
        if result.amount is None or result.amount != payment.charge_amount or result.currency != payment.currency:
            text = (f"{order.payment_method_label}: {result.note or 'the amount received is not the amount of the order'} "
                    f"(expected {payment.charge_amount} {payment.currency}, received {result.amount if result.amount is not None else 'unknown'} "
                    f"{result.currency}). The order is not marked as paid. Check it in your account at the provider.")
            if payment.note != "Needs a check: see the notes":
                payment.note = "Needs a check: see the notes"
                payment.save(update_fields=["note", "updated_at"])
                _tell_staff(order, text)
            return payment
        payment.status, payment.transaction_reference = Payment.Status.SUCCEEDED, result.reference[:120]
        payment.note = "TEST payment: no real money" if payment.is_test else ""
        payment.save(update_fields=["status", "transaction_reference", "note", "updated_at"])
        cancelled = order.status == Order.Status.CANCELLED
        again = order.payment_status not in NOT_PAID
        if not again:
            order.payment_status = Order.PaymentStatus.PAID
            order.payment_method, order.payment_name = payment.method, payment.provider.name if payment.provider else order.payment_name
        order.payment_deadline = None
        order.save(update_fields=["payment_status", "payment_method", "payment_name", "payment_deadline", "updated_at"])
        paid = f"{payment.charge_text} ({payment.transaction_reference})"
        if payment.is_test:
            OrderNote.objects.create(order=order, text="This was a TEST payment: no real money was received. Don't send this order.")
            if payment.provider and not payment.provider.trial_at:
                type(payment.provider).objects.filter(pk=payment.provider_id).update(trial_at=timezone.now())
        if cancelled:
            _tell_staff(order, f"{paid} was paid after this order was cancelled. Pay it back at the provider, or place the order again.")
        elif again:
            _tell_staff(order, f"{paid} was paid although this order was already paid. Pay it back at the provider.")
        else:
            transaction.on_commit(lambda: _emails(order.pk))
        return payment


def refresh(payment, data=None):
    """Ask the provider how the payment stands and write it down. GatewayError when it can't be asked."""
    if not payment.provider or not payment.provider.is_online or not payment.provider_reference:
        return payment
    return settle(payment.pk, payment.provider.gateway.check(payment.provider, payment, data))


def open_payments(order):
    return order.payments.filter(status=Payment.Status.PENDING, provider__isnull=False).exclude(provider_reference="").select_related("provider", "order")


def close_open_payments(order):
    """Before another try, and before an order is given up: is one of the earlier payments paid after all? If not, stop them.

    "paid"; "closed" (none can be paid any more); "open" (not paid, but the provider can't stop it); "unknown" (no answer)."""
    state = "closed"
    for payment in open_payments(order):
        try:
            status = refresh(payment).status
            if status == Payment.Status.SUCCEEDED:
                return "paid"
            if status != Payment.Status.PENDING:
                continue  # the provider says it is over: there is nothing to stop
            if payment.provider.gateway.cancel(payment.provider, payment):
                Payment.objects.filter(pk=payment.pk, status=Payment.Status.PENDING).update(status=Payment.Status.FAILED, note="Not finished")
            elif state == "closed":
                state = "open"
        except GatewayError as error:
            log.warning("Payment %s can't be checked at %s: %s", payment.pk, payment.method, error)
            state = "unknown"
    return state


def release_unpaid(limit=2):
    """Orders whose online payment was never finished: cancel them, put the items back and give the coupon use back. There is no
    timer on this hosting, so this runs when somebody opens the checkout, an item that is out of stock, or the orders list."""
    now = timezone.now()
    waiting = Order.objects.filter(payment_deadline__lt=now, status=Order.Status.PENDING, payment_status__in=NOT_PAID)
    for order in waiting.order_by("payment_deadline")[:limit]:
        # Claimed by moving the time: nobody else does the same work, and a silent provider isn't asked again on every page.
        if not Order.objects.filter(pk=order.pk, payment_deadline=order.payment_deadline).update(payment_deadline=now + ASK_AGAIN):
            continue
        try:
            state = close_open_payments(order)
        except Exception:  # noqa: BLE001 - this runs inside somebody else's page, which must not break
            log.exception("Order %s could not be checked.", order.number)
            state = "unknown"
        last = order.payments.order_by("-created_at").values_list("created_at", flat=True).first() or order.created_at
        if state == "paid" or now - last < {"closed": timedelta(0), "open": HOLD + GRACE, "unknown": GIVE_UP}[state]:
            continue
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=order.pk)
            if order.status != Order.Status.PENDING or order.payment_deadline is None or order.payment_status not in NOT_PAID:
                continue
            order.status, order.payment_deadline = Order.Status.CANCELLED, None
            order.save(update_fields=["status", "payment_deadline", "updated_at"])
            order.restore_stock()
            if order.coupon_id:
                Coupon.objects.filter(pk=order.coupon_id, used_count__gt=0).update(used_count=F("used_count") - 1)
            OrderNote.objects.create(order=order, text="Cancelled automatically: the online payment was not finished in time. Items returned to stock."
                                     + (" The provider could not be asked, so please check there that nothing was paid." if state == "unknown" else ""))
