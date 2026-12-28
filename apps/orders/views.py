from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from apps.cart.cart import Cart
from apps.customers.models import Address
from apps.customers.throttle import form_allowed
from apps.dashboard.owner import can_use_admin
from apps.dashboard.permissions import has
from apps.website.emails import send_email, send_staff_email

from .forms import CheckoutForm
from .invoice import build_invoice_pdf
from .models import Order
from .payments import enabled_gateways, get_gateway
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

    form = CheckoutForm(request.POST or None, user=user, initial=initial)
    if request.method == "POST" and form.is_valid() and not form_allowed(request, "order", 10, form.cleaned_data["email"], 5):
        messages.error(request, "You've placed several orders in a short time. Please wait an hour, or call us to order.")
    elif request.method == "POST" and form.is_valid():
        data = {k: v for k, v in form.cleaned_data.items() if k not in ("payment_method", "save_address")}
        gateway = get_gateway(form.cleaned_data["payment_method"])
        try:
            order = place_order(cart, user=user, data=data, payment_method=gateway.code)
        except CheckoutError as exc:
            messages.error(request, str(exc))
            return redirect("cart:detail")
        if user.is_authenticated and form.cleaned_data.get("save_address"):
            values = {f: data[f] for f in ADDRESS_FIELDS}
            if not user.addresses.filter(**values).exists():
                Address.objects.create(user=user, **values)
        cart.clear()
        request.session["last_order"] = order.number
        send_order_email(order)
        send_staff_order_email(order)
        return redirect(gateway.start(order, request))
    return render(request, "orders/checkout.html", {"cart": cart, "form": form, "gateways": enabled_gateways()})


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


def send_order_email(order):
    """Order confirmation. Uses the console email backend locally (prints to the terminal);
    set EMAIL_BACKEND/EMAIL_HOST… in .env to send real emails."""
    body = (
        f"Hello {order.full_name},\n\nThank you for your order {order.number}.\n\n{order_lines(order)}\n\n"
        f"Total: £{order.total:,.2f}\nPayment: {order.payment_method_label}\n"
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
        f"Total: £{order.total:,.2f}\nPayment: {order.payment_method_label} ({order.get_payment_status_display()})\n\n"
        f"Customer: {order.full_name}\nEmail: {order.email}\nPhone: {order.phone}\n"
        f"Delivery to: {order.shipping_address}\nBilling: {billing}\n"
        f"Customer's note: {order.customer_note or '-'}\n\nOpen it in Dashboard › Orders.\n"
    )
    send_staff_email(f"New order {order.number} — £{order.total:,.2f}", body, reply_to=order.email)
