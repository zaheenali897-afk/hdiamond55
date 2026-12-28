from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from apps.cart.cart import Cart
from apps.customers.models import Address
from apps.customers.throttle import form_allowed
from apps.dashboard.owner import can_use_admin
from apps.dashboard.permissions import has
from apps.payments import services as payments
from apps.payments.eligibility import Options, is_tester
from apps.payments.forms import PaymentChoice
from apps.website.emails import send_email, send_staff_email

from .forms import CheckoutForm
from .invoice import build_invoice_pdf
from .models import Order
from .services import CheckoutError, place_order

ADDRESS_FIELDS = ["full_name", "phone", "line1", "line2", "city", "postcode", "country"]


def checkout(request):
    cart = Cart(request)
    if not cart.lines:
        messages.info(request, "Your bag is empty.")
        return redirect("cart:detail")
    user = request.user
    initial = {}
    if user.is_authenticated:
        initial = {"email": user.email, "full_name": user.get_full_name()}
        address = user.addresses.filter(is_default=True).first()
        if address:
            initial.update({f: getattr(address, f) for f in ADDRESS_FIELDS})

    payments.release_unpaid()
    posted = request.method == "POST"
    form = CheckoutForm(request.POST if posted else None, user=user, initial=initial)
    values = request.POST if posted else {**{n: f.initial or "" for n, f in form.fields.items()}, **initial}
    same = "billing_same_as_shipping" in values if posted else True
    total = cart.total
    choice = PaymentChoice(Options(values.get("country", ""), "" if same else values.get("billing_country", ""), total, user), values)
    if not posted:
        pass
    elif "update" in request.POST:  # “Show ways to pay” without JavaScript
        form = CheckoutForm(user=user, initial={**{n: values.get(n, "") for n in form.fields}, "billing_same_as_shipping": same})
    elif form.is_valid() & choice.is_valid():
        if not form_allowed(request, "order", 10, form.cleaned_data["email"], 5):
            messages.error(request, "You've placed several orders in a short time. Please wait an hour, or call us to order.")
        else:
            return _order(request, cart, form, choice.offer, total)
    return render(request, "orders/checkout.html", {"cart": cart, "form": form, "choice": choice, "tester": is_tester(user)})


def _order(request, cart, form, offer, total):
    user = request.user
    data = {k: v for k, v in form.cleaned_data.items() if k != "save_address"}
    try:
        order = place_order(cart, user=user, data=data, payment_method=offer.code, total=total)
    except CheckoutError as exc:
        messages.error(request, str(exc))
        return redirect("cart:detail")
    if user.is_authenticated and form.cleaned_data.get("save_address"):
        values = {f: data[f] for f in ADDRESS_FIELDS}
        if not user.addresses.filter(**values).exists():
            Address.objects.create(user=user, **values)
    cart.clear()
    request.session["last_order"] = order.number
    try:
        return payments.start(request, order, offer)
    except payments.CannotStart:
        messages.error(request, "Your order is saved, but this way to pay isn't available right now. Please choose another one, or call us.")
        return redirect("payments:pay", number=order.number)


def _get_visible_order(request, number):
    order = get_object_or_404(Order, number=number)
    user = request.user
    allowed = (
        (user.is_authenticated and (order.user_id == user.id or can_use_admin(user) and has(user, "orders.view_order")))
        or request.session.get("last_order") == order.number  # guest who just placed it
    )
    if not allowed:
        raise Http404
    return order


def confirmation(request, number):
    order = _get_visible_order(request, number)
    return render(request, "orders/confirmation.html", {"order": order})


def invoice(request, number):
    order = _get_visible_order(request, number)
    pdf = build_invoice_pdf(order)
    response = HttpResponse(pdf, content_type="application/pdf")
    disposition = "attachment" if request.GET.get("download") else "inline"
    response["Content-Disposition"] = f'{disposition}; filename="invoice-{order.number}.pdf"'
    return response


def order_lines(order, sku=False):
    return "\n".join(f"  {i.quantity} × {i.product_name}{f' ({i.options})' if i.options else ''}"
                     f"{f' [SKU {i.sku}]' if sku else ''} — £{i.line_total:,.2f}" for i in order.items.all())


def _payment_text(order):
    text = f"{order.payment_method_label} ({order.get_payment_status_display()})" + (f" — {order.charged}" if order.charged else "")
    if order.payment and order.payment.is_test:
        text += " — TEST, no real money"
    instructions = order.payment_instructions
    return text + (f"\n\nHow to pay\nAmount: {order.payment.charge_text}\nReference: {order.number}\n{instructions}\n" if instructions else "")


def send_order_email(order):
    """Order confirmation. Uses the console email backend locally (prints to the terminal);
    set EMAIL_BACKEND/EMAIL_HOST… in .env to send real emails."""
    body = (
        f"Hello {order.full_name},\n\nThank you for your order {order.number}.\n\n{order_lines(order)}\n\n"
        f"Total: £{order.total:,.2f}\nPayment: {_payment_text(order)}\n"
        f"Delivery to: {order.shipping_address}\n\nWe'll be in touch to confirm.\n"
    )
    send_email(f"Your order {order.number}", body, order.email)


def send_staff_order_email(order):
    """New-order notification to the address in Dashboard › Site settings."""
    billing = "Same as delivery" if order.billing_same_as_shipping else ", ".join(order.billing_lines)
    body = (
        f"New order {order.number} from the website.\n\n{order_lines(order, sku=True)}\n\n"
        f"Subtotal: £{order.subtotal:,.2f}\nDiscount: £{order.discount:,.2f}"
        f"{f' ({order.coupon_code})' if order.coupon_code else ''}\nDelivery: £{order.shipping:,.2f}\n"
        f"Total: £{order.total:,.2f}\nPayment: {_payment_text(order)}\n\n"
        f"Customer: {order.full_name}\nEmail: {order.email}\nPhone: {order.phone}\n"
        f"Delivery to: {order.shipping_address}\nBilling: {billing}\n"
        f"Customer's note: {order.customer_note or '-'}\n\nOpen it in Dashboard › Orders.\n"
    )
    send_staff_email(f"New order {order.number} — £{order.total:,.2f}", body, reply_to=order.email)
