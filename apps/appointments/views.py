from django.contrib import messages
from django.shortcuts import redirect, render

from apps.customers.throttle import form_allowed

from .forms import AppointmentForm
from .services import send_request_emails


def book(request):
    initial = {}
    if request.user.is_authenticated:
        initial = {"name": request.user.get_full_name(), "email": request.user.email}
    sku = request.GET.get("product", "").strip()[:60]
    if sku:  # "Book appointment" on a product page: mention the piece in the message (the visitor can edit it)
        from apps.products.models import Product
        product = Product.objects.active().filter(sku__iexact=sku).first()
        if product:
            initial["message"] = f"I'd like to see: {product.name} ({product.sku})"
    if interest := request.GET.get("interest", "").strip()[:120]:  # e.g. the menu link “Bespoke design”
        initial["interest"] = interest
    form = AppointmentForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid() and not form_allowed(request, "booking", 5, form.cleaned_data["email"], 3):
        messages.error(request, "You've sent several requests already. Please wait an hour, or call us.")
    elif request.method == "POST" and form.is_valid():
        appt = form.save(commit=False)
        if request.user.is_authenticated:
            appt.user = request.user
        appt.save()
        send_request_emails(appt)
        messages.success(request, f"Thank you, {appt.name}. We've received your request for {appt.date:%A %d %B} at {appt.time} and will confirm by email.")
        return redirect("appointments:book")
    return render(request, "appointments/book.html", {"form": form})
