"""Pages around a payment: the choices at checkout, paying an open order, coming back from a provider, and webhooks."""
import logging

from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.cart.cart import Cart
from apps.customers.throttle import form_allowed
from apps.orders.models import Payment

from . import services
from .eligibility import Options, is_tester
from .forms import PaymentChoice
from .gateways.base import BadSignature, GatewayError
from .models import PaymentProvider

log = logging.getLogger(__name__)


@never_cache
@require_GET
def options(request):
    """The payment part of the checkout again, for another country or currency (checkout.js)."""
    data = {k: request.GET.get(k, "")[:60] for k in ("country", "billing_country", "currency", "payment_method")}
    found = Options(data["country"], data["billing_country"], Cart(request).total, request.user)
    return render(request, "payments/_options.html", {"choice": PaymentChoice(found, data), "tester": is_tester(request.user)})


@never_cache
def pay(request, number):
    """Pay an order whose online payment wasn't finished, the same way or another."""
    from apps.orders.views import _get_visible_order

    order = _get_visible_order(request, number)
    if not order.is_waiting_for_payment:
        return redirect("orders:confirmation", number=order.number)
    found = Options(order.country, "" if order.billing_same_as_shipping else order.billing_country, order.total, request.user)
    choice = PaymentChoice(found, request.POST if request.method == "POST" else request.GET)
    if request.method == "POST" and "update" not in request.POST and choice.is_valid():
        if not form_allowed(request, "pay", 15, order.email, 10):
            messages.error(request, "You've tried several times in a short time. Please wait an hour, or call us.")
        else:
            if services.close_open_payments(order) == "paid":
                return redirect("orders:confirmation", number=order.number)
            try:
                return services.start(request, order, choice.offer)
            except services.CannotStart:
                messages.error(request, "This way to pay isn't available right now. Please choose another one, or call us.")
                return redirect("payments:pay", number=order.number)
    return render(request, "payments/pay.html", {"order": order, "choice": choice, "tester": is_tester(request.user)})


@csrf_exempt  # some providers send the customer back with a form; nothing in it is believed (Gateway.check)
@never_cache
@require_http_methods(["GET", "POST"])
def come_back(request, token):
    """The customer comes back from the provider. A form from another website arrives without the session, so it is
    followed by a normal page."""
    payment = get_object_or_404(Payment.objects.select_related("order", "provider"), token=token)
    try:
        payment = services.refresh(payment, request.POST.dict() if request.method == "POST" else None)
    except BadSignature:
        log.warning("A return message for payment %s had a wrong signature.", payment.pk)
    except GatewayError as error:
        log.warning("Payment %s can't be checked at %s: %s", payment.pk, payment.method, error)
    if request.method == "POST":
        return redirect("payments:return", token=token)
    order = payment.order
    mine = (request.user.is_authenticated and order.user_id == request.user.pk) or request.session.get("last_order") == order.number
    if not mine:  # another browser, or signed out meanwhile: say how it went, without the order itself
        return render(request, "payments/result.html", {"payment": payment, "paid": payment.status == Payment.Status.SUCCEEDED})
    if order.is_waiting_for_payment and (payment.status == Payment.Status.FAILED or "stopped" in request.GET):
        messages.info(request, "The payment wasn't finished, and nothing was ordered twice. You can try again or choose another way to pay.")
        return redirect("payments:pay", number=order.number)
    return redirect("orders:confirmation", number=order.number)


@csrf_exempt  # signed by the provider instead
@sensitive_post_parameters()
@require_POST
def webhook(request, code):
    """A message from the provider. It is only the reason to ask the provider: `refresh` believes its answer, not the message."""
    provider = get_object_or_404(PaymentProvider, code=code)
    try:
        size = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        size = 0
    if not provider.is_online or size > 300_000:
        return HttpResponse(status=404)
    try:
        about = provider.gateway.webhook(provider, request)
        if about and about[0]:
            reference, data = str(about[0]), about[1]
            payments = Payment.objects.select_related("order", "provider").filter(provider=provider)
            payment = payments.filter(provider_reference=reference).first() or payments.filter(token=reference).first()
            if payment:
                services.refresh(payment, data)
    except BadSignature:
        return HttpResponse("Wrong signature", status=400)
    except (ValueError, TypeError, AttributeError, KeyError):
        return HttpResponse("Not understood", status=400)
    except GatewayError as error:
        log.warning("Webhook of %s: %s", code, error)
        return HttpResponse("Try again later", status=503)
    return JsonResponse({"received": True})
