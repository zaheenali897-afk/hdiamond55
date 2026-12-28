"""
Custom admin dashboard views.

Every view here uses StaffRequiredMixin: only the owner, and staff accounts with the permission for that page
(permissions.py), get in. Everyone else gets a 403 page (middleware.py).
"""
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django import forms
from django.contrib import messages

from apps.dashboard.form_errors import report_form_errors
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.utils import timezone
from django.contrib.auth import views as auth_views
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Exists, F, Max, OuterRef, ProtectedError, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import DeleteView, ListView, TemplateView

from apps.appointments.models import Appointment
from apps.orders.invoice import build_invoice_pdf
from apps.orders.models import Order, OrderItem, OrderNote, Payment
from apps.orders.services import RefundError, record_refund
from apps.payments.services import close_open_payments, release_unpaid
from apps.products.models import (
    Attribute, AttributeValue, Category, Product, ProductImage, ProductVariation, Review, VariationImage,
)
from apps.website.media_files import delete_file
from apps.website.models import HomePage, SiteSettings

from . import permissions
from .forms import (
    CustomerForm, HomePageForm, OrderNoteForm, OrderStatusForm, PaymentRecordForm, ProductForm, ProductImageFormSet, RefundForm,
    SiteSettingsForm, VariationFormSet, resource_form_for, unique_variation_sku,
)
from .owner import can_use_admin
from .resources import REGISTRY

User = get_user_model()

LOW_STOCK_LEVEL = 3


class StaffRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    login_url = reverse_lazy("customers:login")

    def test_func(self):
        request, match = self.request, self.request.resolver_match
        return can_use_admin(request.user) and permissions.allowed(
            request.user, match.url_name, match.kwargs, request.method not in ("GET", "HEAD", "OPTIONS"), request.POST)

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            raise PermissionDenied("Staff access only.")
        return super().handle_no_permission()


class StaffPermissionMixin(StaffRequiredMixin):
    """Staff AND a specific Django permission (superusers always pass).
    Give staff members permissions in /django-admin/ › Users."""

    permission_required = None

    def test_func(self):
        user = self.request.user
        return super().test_func() and (not self.permission_required or user.has_perm(self.permission_required))


class DashboardLogoutView(auth_views.LogoutView):
    next_page = reverse_lazy("customers:login")


# --------------------------------------------------------------------------
# Overview
# --------------------------------------------------------------------------
class DashboardHomeView(StaffRequiredMixin, TemplateView):
    template_name = "dashboard/home.html"

    def get_context_data(self, **kwargs):
        """Staff see only the parts they have the permission for."""
        ctx = super().get_context_data(**kwargs)
        user, today = self.request.user, timezone.localdate()
        ctx.update(now=timezone.now(), stats=[], see_orders=permissions.has(user, "orders.view_order"),
                   see_products=permissions.has(user, "products.view_product"),
                   see_appointments=permissions.has(user, "appointments.view_appointment"),
                   see_reviews=permissions.has(user, "products.view_review"))
        if ctx["see_orders"]:
            self.add_orders(ctx, today)
        if permissions.has(user, "auth.view_user"):
            ctx["stats"].append({"label": "Customers", "value": User.objects.filter(is_staff=False).count(), "icon": "fa-users",
                                 "url": reverse("dashboard:customer_list")})
        if ctx["see_products"]:
            ctx["stats"].append({"label": "Active products", "value": Product.objects.filter(is_active=True).count(),
                                 "icon": "fa-gem", "url": reverse("dashboard:product_list")})
            ctx["low_stock"] = Product.objects.filter(
                stock_quantity__lte=LOW_STOCK_LEVEL, is_active=True).order_by("stock_quantity")[:6]
        if ctx["see_appointments"]:
            ctx["upcoming"] = Appointment.objects.filter(date__gte=today).exclude(
                status="cancelled").order_by("date", "time")[:5]
        if ctx["see_reviews"]:
            ctx["pending_reviews"] = Review.objects.pending().count()
        return ctx

    @staticmethod
    def add_orders(ctx, today):
        live_orders = Order.objects.exclude(status=Order.Status.CANCELLED)

        # Revenue per day for the last 30 days (cancelled orders excluded)
        start = today - timedelta(days=29)
        daily = {row["day"]: row for row in live_orders.filter(created_at__date__gte=start)
                 .annotate(day=TruncDate("created_at")).values("day")
                 .annotate(revenue=Sum("total"), n=Count("id"))}
        days = []
        for i in range(30):
            d = start + timedelta(days=i)
            row = daily.get(d, {})
            days.append({"date": d, "revenue": row.get("revenue") or Decimal("0"), "orders": row.get("n", 0)})
        peak = max((d["revenue"] for d in days), default=0) or 1
        for d in days:
            d["height"] = max(2, round(float(d["revenue"]) * 100 / float(peak))) if d["revenue"] else 2

        status_counts = dict(Order.objects.values_list("status").annotate(n=Count("id")))
        total_orders = sum(status_counts.values()) or 1
        by_status = [{"key": k, "label": label, "n": status_counts.get(k, 0),
                      "pct": round(status_counts.get(k, 0) * 100 / total_orders)} for k, label in Order.Status.choices]

        top_products = (OrderItem.objects.exclude(order__status=Order.Status.CANCELLED)
                        .values("product_name").annotate(qty=Sum("quantity"), revenue=Sum(F("unit_price") * F("quantity")))
                        .order_by("-qty")[:5])
        month_revenue = sum(d["revenue"] for d in days)
        ctx.update(
            stats=[
                {"label": "Sales, last 30 days", "value": f"£{month_revenue:,.2f}", "icon": "fa-sterling-sign", "url": reverse("dashboard:order_list")},
                {"label": "Orders to handle", "value": Order.objects.filter(status__in=["pending", "confirmed", "processing"]).count(), "icon": "fa-bag-shopping", "url": reverse("dashboard:order_list") + "?status=pending"},
            ],
            days=days,
            month_total=sum(d["revenue"] for d in days),
            month_orders=sum(d["orders"] for d in days),
            by_status=by_status,
            top_products=top_products,
            recent_orders=Order.objects.order_by("-created_at")[:6],
        )


# --------------------------------------------------------------------------
# Orders
# --------------------------------------------------------------------------
class OrderListView(StaffRequiredMixin, ListView):
    template_name = "dashboard/orders/list.html"
    context_object_name = "orders"
    paginate_by = 20

    def get(self, request, *args, **kwargs):
        release_unpaid()
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        qs = Order.objects.annotate(lines=Count("items"))
        g = self.request.GET
        if q := g.get("q", "").strip():
            qs = qs.filter(Q(number__icontains=q) | Q(full_name__icontains=q) | Q(email__icontains=q) | Q(phone__icontains=q))
        if g.get("status") in Order.Status.values:
            qs = qs.filter(status=g["status"])
        if g.get("payment") in Order.PaymentStatus.values:
            qs = qs.filter(payment_status=g["payment"])
        if g.get("date_from"):
            qs = qs.filter(created_at__date__gte=g["date_from"])
        if g.get("date_to"):
            qs = qs.filter(created_at__date__lte=g["date_to"])
        return qs.order_by("-created_at")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)
        ctx.update(filters=self.request.GET, querystring=params.urlencode(), statuses=Order.Status.choices,
                   payment_statuses=Order.PaymentStatus.choices)
        return ctx


class OrderDetailView(StaffRequiredMixin, View):
    template_name = "dashboard/orders/detail.html"

    def get_order(self, pk):
        return get_object_or_404(Order.objects.select_related("user", "coupon").prefetch_related(
            "items__product", "items__variation", "payments", "notes__author"), pk=pk)

    def render_page(self, order, status_form=None, payment_form=None, note_form=None, refund_form=None):
        can_refund = self.request.user.has_perm("orders.process_refund")
        return render(self.request, self.template_name, {
            "order": order,
            "status_form": status_form or OrderStatusForm(instance=order),
            "payment_form": payment_form or PaymentRecordForm(
                prefix="payment", initial={"amount": order.total, "status": Payment.Status.SUCCEEDED}),
            "note_form": note_form or OrderNoteForm(prefix="note"),
            "refund_form": refund_form or RefundForm(prefix="refund", initial={"amount": order.refundable_amount or None}),
            "can_refund": can_refund,
            "can_cancel": order.status != Order.Status.CANCELLED,
        })

    def get(self, request, pk):
        return self.render_page(self.get_order(pk))

    def post(self, request, pk):
        order = self.get_order(pk)
        action = request.POST.get("action")
        if action == "status":
            old_status = order.status
            form = OrderStatusForm(request.POST, instance=order)
            if old_status == Order.Status.CANCELLED and request.POST.get("status") != Order.Status.CANCELLED:
                messages.error(request, "A cancelled order can't be reopened (its stock was returned). Create a new order instead.")
                return redirect("dashboard:order_detail", pk=order.pk)
            if not form.is_valid():
                return self.render_page(order, status_form=form)
            with transaction.atomic():
                order = form.save()
                if order.status == Order.Status.CANCELLED and not order.stock_restored:
                    order.restore_stock()
                if old_status != order.status:
                    OrderNote.objects.create(order=order, author=request.user,
                                             text=f"Status changed from {Order.Status(old_status).label} to {order.get_status_display()}.")
            if old_status != order.status and order.status == Order.Status.CANCELLED:
                close_open_payments(order)  # its payment page must not take money any more
            if old_status != order.status and form.cleaned_data.get("notify_customer"):
                send_mail(f"Your order {order.number} is now {order.get_status_display().lower()}",
                          f"Hello {order.full_name},\n\nYour order {order.number} is now: {order.get_status_display()}.\n\nThank you.",
                          None, [order.email], fail_silently=True)
            messages.success(request, f"Order {order.number} updated.")
        elif action == "cancel":
            if order.status == Order.Status.CANCELLED:
                messages.info(request, "This order is already cancelled.")
            else:
                with transaction.atomic():
                    order.status = Order.Status.CANCELLED
                    order.save(update_fields=["status", "updated_at"])
                    order.restore_stock()
                    OrderNote.objects.create(order=order, author=request.user, text="Order cancelled; items returned to stock.")
                close_open_payments(order)  # its payment page must not take money any more
                messages.success(request, f"Order {order.number} cancelled and its items returned to stock.")
        elif action == "payment":
            form = PaymentRecordForm(request.POST, prefix="payment")
            if not form.is_valid():
                return self.render_page(order, payment_form=form)
            if form.cleaned_data["status"] == Payment.Status.REFUNDED and not request.user.has_perm("orders.process_refund"):
                messages.error(request, "You don't have permission to record refunds.")
                return redirect("dashboard:order_detail", pk=order.pk)
            if form.cleaned_data["status"] == Payment.Status.REFUNDED:
                try:
                    record_refund(order.pk, amount=form.cleaned_data["amount"], staff=request.user,
                                  note=form.cleaned_data["note"], reference=form.cleaned_data["transaction_reference"])
                except RefundError as exc:
                    form.add_error("amount", str(exc))
                    return self.render_page(self.get_order(pk), payment_form=form)
                messages.success(request, "Refund recorded.")
                return redirect("dashboard:order_detail", pk=order.pk)
            payment = form.save(commit=False)
            payment.order, payment.method, payment.recorded_by = order, order.payment_method, request.user
            payment.save()
            mapping = {Payment.Status.SUCCEEDED: Order.PaymentStatus.PAID, Payment.Status.FAILED: Order.PaymentStatus.FAILED}
            if payment.status in mapping:
                order.payment_status = mapping[payment.status]
                order.save(update_fields=["payment_status", "updated_at"])
            messages.success(request, "Payment recorded.")
        elif action == "refund":
            if not request.user.has_perm("orders.process_refund"):
                raise PermissionDenied("You don't have permission to process refunds.")
            form = RefundForm(request.POST, prefix="refund")
            if not form.is_valid():
                return self.render_page(order, refund_form=form)
            amount = form.cleaned_data["amount"]
            try:
                record_refund(order.pk, amount=amount, staff=request.user, note=form.cleaned_data["reason"][:250],
                              reason=form.cleaned_data["reason"], restock=form.cleaned_data["restock"])
            except RefundError as exc:
                form.add_error("amount", str(exc))
                return self.render_page(self.get_order(pk), refund_form=form)
            messages.success(request, f"Refund of £{amount} recorded.")
        elif action == "note":
            form = OrderNoteForm(request.POST, prefix="note")
            if not form.is_valid():
                return self.render_page(order, note_form=form)
            OrderNote.objects.create(order=order, author=request.user, text=form.cleaned_data["text"])
            messages.success(request, "Note added.")
        elif action == "delete_note":
            note = get_object_or_404(OrderNote, pk=request.POST.get("note"), order=order)
            if note.author_id != request.user.pk and not request.user.is_superuser:
                messages.error(request, "You can only delete your own notes.")
            else:
                note.delete()
                messages.success(request, "Note deleted.")
        return redirect("dashboard:order_detail", pk=order.pk)


class OrderInvoiceView(StaffRequiredMixin, View):
    def get(self, request, pk):
        order = get_object_or_404(Order, pk=pk)
        response = HttpResponse(build_invoice_pdf(order), content_type="application/pdf")
        disposition = "attachment" if request.GET.get("download") else "inline"
        response["Content-Disposition"] = f'{disposition}; filename="invoice-{order.number}.pdf"'
        return response


# --------------------------------------------------------------------------
# Customers
# --------------------------------------------------------------------------
class CustomerListView(StaffRequiredMixin, ListView):
    template_name = "dashboard/customers/list.html"
    context_object_name = "customers"
    paginate_by = 20

    def get_queryset(self):
        qs = User.objects.filter(is_staff=False).annotate(
            order_count=Count("orders", distinct=True),
            spent=Sum("orders__total", filter=~Q(orders__status=Order.Status.CANCELLED)),
        )
        if q := self.request.GET.get("q", "").strip():
            qs = qs.filter(Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(username__icontains=q))
        sort = {"spent": "-spent", "orders": "-order_count", "name": "first_name"}.get(self.request.GET.get("sort"), "-date_joined")
        return qs.order_by(F(sort.lstrip("-")).desc(nulls_last=True) if sort.startswith("-") else sort)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)
        ctx.update(filters=self.request.GET, querystring=params.urlencode())
        return ctx


class CustomerDetailView(StaffRequiredMixin, View):
    def get(self, request, pk):
        customer = get_object_or_404(User, pk=pk, is_staff=False)
        orders = customer.orders.all()
        return render(request, "dashboard/customers/detail.html", {
            "customer": customer,
            "orders": orders,
            "spent": orders.exclude(status=Order.Status.CANCELLED).aggregate(v=Sum("total"))["v"] or 0,
            "addresses": customer.addresses.all(),
            "wishlist": customer.wishlist.select_related("product")[:12],
            "reviews": customer.reviews.select_related("product")[:10],
            "appointments": customer.appointments.all()[:10],
        })

    def post(self, request, pk):
        """Block / unblock (needs the “Can change user” permission)."""
        if not request.user.has_perm("auth.change_user"):
            raise PermissionDenied("You don't have permission to block customers.")
        customer = get_object_or_404(User, pk=pk, is_staff=False)
        customer.is_active = not customer.is_active
        customer.save(update_fields=["is_active"])
        messages.success(request, f"{customer.email} {'re-activated' if customer.is_active else 'blocked from signing in'}.")
        return redirect("dashboard:customer_detail", pk=pk)


class CustomerEditView(StaffPermissionMixin, View):
    permission_required = "auth.change_user"
    template_name = "dashboard/customers/form.html"

    def get(self, request, pk):
        customer = get_object_or_404(User, pk=pk, is_staff=False)
        return render(request, self.template_name, {"form": CustomerForm(instance=customer), "customer": customer})

    def post(self, request, pk):
        customer = get_object_or_404(User, pk=pk, is_staff=False)
        form = CustomerForm(request.POST, instance=customer)
        if not form.is_valid():
            report_form_errors(request, form)
            return render(request, self.template_name, {"form": form, "customer": customer})
        form.save()
        messages.success(request, "Customer details saved.")
        return redirect("dashboard:customer_detail", pk=pk)


# --------------------------------------------------------------------------
# Website settings (single-row tables)
# --------------------------------------------------------------------------
SITE_SETTINGS_SECTIONS = [
    ("Brand", ["site_name", "logo", "favicon"]),
    ("Top bar & header", ["announcement_left", "announcement_center", "header_button_text", "header_button_url"]),
    ("Contact details", ["phone", "email", "address", "opening_hours", "opening_hours_note"]),
    ("Footer", ["footer_col1_title", "footer_col2_title", "footer_col3_title", "footer_contact_title", "footer_button_text",
                "footer_note", "copyright_text", "credit_text"]),
    ("Social media", ["facebook_url", "instagram_url", "tiktok_url", "pinterest_url", "youtube_url"]),
    ("Delivery, prices & coupons", ["shipping_fee", "free_shipping_over", "prices_note", "show_coupon_field"]),
    ("Website colours", ["colour_navy", "colour_gold", "colour_cream", "colour_dark_navy"]),
    ("Product page buttons", ["add_to_bag_text", "choose_stone_text", "appointment_button_text", "call_button_text",
                              "whatsapp_button_text", "wishlist_button_text", "whatsapp_number", "whatsapp_message"]),
    ("Ring size guide", ["size_guide_text", "size_guide_link_text", "size_guide_url"]),
    ("Product information (all products)", ["shipping_info", "returns_info"]),
]
HOMEPAGE_SECTIONS = [
    ("Hero banner", ["hero_eyebrow", "hero_heading", "hero_heading_italic", "hero_text", "hero_image",
                     "hero_button1_text", "hero_button1_url", "hero_button2_text", "hero_button2_url"]),
    ("Section headings", ["begin_eyebrow", "begin_title", "make_title", "make_subtitle", "styles_title", "styles_subtitle", "shapes_title"]),
    ("Engagement favourites", ["favourites_eyebrow", "favourites_title", "favourites_text",
                               "favourites_button_text", "favourites_button_url", "favourites_limit", "favourites_category"]),
    ("Workshop section", ["workshop_eyebrow", "workshop_title", "workshop_text", "workshop_points", "workshop_image",
                          "workshop_button_text", "workshop_button_url", "workshop_footnote_title", "workshop_footnote"]),
    ("New this season (Fresh from London)", ["new_eyebrow", "new_title", "new_text", "new_button_text", "new_button_url",
                                             "new_limit", "new_category"]),
    ("Plan your visit banner", ["visit_eyebrow", "visit_title", "visit_text", "visit_button_text", "visit_button_url"]),
    ("The making path", ["making_title", "making_text", "making_button_text", "making_button_url"]),
    ("About / London jewellery house", ["about_title", "about_text", "about_image", "about_button_text", "about_button_url"]),
    ("FAQ section", ["faq_title"]),
]


class SingletonEditView(StaffRequiredMixin, View):
    """Edit part of a single-row settings table. Only the fields listed in `sections` are on the form,
    so saving one page never touches the fields of another."""

    template_name = "dashboard/settings_form.html"
    model = None
    form_class = None
    sections = ()
    title = ""
    intro = ""
    public_url = "/"

    def get_form_class(self):
        fields = [f for _, names in self.sections for f in names]
        return forms.modelform_factory(self.model, form=self.form_class, fields=fields)

    def render_form(self, form):
        sections = [(name, [form[f] for f in fields]) for name, fields in self.sections]
        return render(self.request, self.template_name, {"form": form, "sections": sections, "title": self.title,
                                                         "intro": self.intro, "public_url": self.public_url})

    def get(self, request):
        return self.render_form(self.get_form_class()(instance=self.model.load()))

    def post(self, request):
        form = self.get_form_class()(request.POST, request.FILES, instance=self.model.load())
        if form.is_valid():
            form.save()
            messages.success(request, f"{self.title} saved. The website is updated.")
            return redirect(request.path)
        report_form_errors(request, form)
        return self.render_form(form)


class SiteSettingsView(SingletonEditView):
    model, form_class = SiteSettings, SiteSettingsForm
    sections = [s for s in SITE_SETTINGS_SECTIONS if s[0] in ("Top bar & header", "Contact details", "Delivery, prices & coupons")]
    title = "Site settings"
    intro = "Top bar, header button, contact details, delivery fee and coupons — used on every page."


class FooterSettingsView(SingletonEditView):
    model, form_class = SiteSettings, SiteSettingsForm
    sections = [s for s in SITE_SETTINGS_SECTIONS if s[0] in ("Footer", "Social media")]
    title = "Footer settings"
    intro = "Footer titles, texts and social links. The footer link lists themselves are under “Menus & footer links”."


class AppearanceSettingsView(SingletonEditView):
    model, form_class = SiteSettings, SiteSettingsForm
    sections = [s for s in SITE_SETTINGS_SECTIONS if s[0] in ("Brand", "Website colours")]
    title = "Appearance settings"
    intro = ("Logo, favicon and the main colours of the PUBLIC website (the originals are navy #1D2B4A, gold #B8955D, "
             "cream #F7F5F1, dark navy #152238). For the dashboard's own colours use “Dashboard theme”.")


class ProductPageSettingsView(SingletonEditView):
    model, form_class = SiteSettings, SiteSettingsForm
    sections = [s for s in SITE_SETTINGS_SECTIONS if s[0] in (
        "Product page buttons", "Ring size guide", "Product information (all products)")]
    title = "Product page settings"
    intro = ("Button labels, the WhatsApp number and the Shipping / Returns texts shown on every product page. "
             "A product can have its own Shipping and Returns text in its edit page.")


class HomePageEditView(SingletonEditView):
    model, form_class, sections = HomePage, HomePageForm, HOMEPAGE_SECTIONS
    title = "Homepage"
    intro = "The texts, buttons and images of every original section in one list. Saving here is live at once. To see changes before "\
            "customers do, use “Homepage management”."


# --------------------------------------------------------------------------
# Generic list / add / edit / delete for everything in resources.py
# --------------------------------------------------------------------------
class ResourceMixin(StaffRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        self.resource = REGISTRY.get(kwargs.get("resource"))
        if not self.resource:
            raise Http404
        return super().dispatch(request, *args, **kwargs)

    def base_context(self):
        return {"resource": self.resource}


class ResourceListView(ResourceMixin, ListView):
    template_name = "dashboard/crud/list.html"
    context_object_name = "items"
    paginate_by = 25

    def filter_options(self):
        options = []
        for name in self.resource.filters:
            f = self.resource.model._meta.get_field(name)
            if f.choices:
                choices = [(str(k), v) for k, v in f.choices]
            elif f.get_internal_type() == "BooleanField":
                choices = [("1", "Yes"), ("0", "No")]
            elif f.is_relation:
                choices = [(str(o.pk), str(o)) for o in f.related_model.objects.all()[:200]]
            else:
                continue
            options.append({"name": name, "label": f.verbose_name.capitalize(), "choices": choices,
                            "value": self.request.GET.get(name, "")})
        return options

    def get_queryset(self):
        r = self.resource
        qs = r.model.objects.all()
        if r.select_related:
            qs = qs.select_related(*r.select_related)
        if (q := self.request.GET.get("q", "").strip()) and r.search:
            cond = Q()
            for f in r.search:
                cond |= Q(**{f"{f}__icontains": q})
            qs = qs.filter(cond)
        for name in r.filters:
            value = self.request.GET.get(name)
            if value in (None, ""):
                continue
            f = r.model._meta.get_field(name)
            if f.get_internal_type() == "BooleanField":
                value = value == "1"
            qs = qs.filter(**{name: value})
        return qs.order_by(*r.ordering) if r.ordering else qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)
        link_col = next((a for a, _ in self.resource.columns if a not in ("image", "swatch")), None)
        ctx.update(self.base_context(), filter_options=self.filter_options(), querystring=params.urlencode(),
                   filters=self.request.GET, link_col=link_col)
        return ctx


class ResourceFormView(ResourceMixin, View):
    template_name = "dashboard/crud/form.html"

    def get_object(self):
        pk = self.kwargs.get("pk")
        if pk:
            return get_object_or_404(self.resource.model, pk=pk)
        if not self.resource.can_add:
            raise Http404
        return self.resource.model()

    def render_form(self, form, obj):
        public = self.resource.public_url(obj) if (self.resource.public_url and obj.pk) else None
        return render(self.request, self.template_name, {"form": form, "object": obj, "public_url": public, **self.base_context()})

    def get(self, request, *args, **kwargs):
        obj = self.get_object()
        initial = {k: v for k, v in request.GET.items() if k in self.resource.fields}  # e.g. ?section=promo
        return self.render_form(resource_form_for(self.resource)(instance=obj, initial=initial), obj)

    def post(self, request, *args, **kwargs):
        obj = self.get_object()
        is_new = obj.pk is None
        form = resource_form_for(self.resource)(request.POST, request.FILES, instance=obj)
        if form.is_valid():
            obj = form.save()
            messages.success(request, f"{self.resource.singular.capitalize()} “{obj}” {'created' if is_new else 'saved'}.")
            if "save_continue" in request.POST:
                return redirect("dashboard:resource_edit", resource=self.resource.slug, pk=obj.pk)
            return redirect("dashboard:resource_list", resource=self.resource.slug)
        report_form_errors(request, form)
        return self.render_form(form, obj)


class ResourceDeleteView(ResourceMixin, View):
    def get(self, request, resource, pk):
        obj = get_object_or_404(self.resource.model, pk=pk)
        return render(request, "dashboard/confirm_delete.html", {
            "object": obj, "object_type": self.resource.singular,
            "cancel_url": reverse("dashboard:resource_list", kwargs={"resource": resource}),
        })

    def post(self, request, resource, pk):
        obj = get_object_or_404(self.resource.model, pk=pk)
        name = str(obj)
        try:
            obj.delete()
        except ProtectedError:
            messages.error(request, f"“{name}” is still in use (e.g. it has products). Move or delete those first.")
            return redirect("dashboard:resource_list", resource=resource)
        messages.success(request, f"{self.resource.singular.capitalize()} “{name}” deleted.")
        return redirect("dashboard:resource_list", resource=resource)


class ResourceToggleView(ResourceMixin, View):
    def post(self, request, resource, pk, field):
        if field not in self.resource.toggles:
            raise Http404
        obj = get_object_or_404(self.resource.model, pk=pk)
        setattr(obj, field, not getattr(obj, field))
        obj.save()
        messages.success(request, f"“{obj}” updated.")
        nxt = request.POST.get("next", "")
        return redirect(nxt if nxt.startswith("/dashboard/") else reverse("dashboard:resource_list", kwargs={"resource": resource}))


# --------------------------------------------------------------------------
# Products
# --------------------------------------------------------------------------
class ProductListView(StaffRequiredMixin, ListView):
    template_name = "dashboard/products/list.html"
    context_object_name = "products"
    paginate_by = 15

    SORTS = {
        "newest": "-created_at",
        "oldest": "created_at",
        "name": "name",
        "-name": "-name",
        "sku": "sku",
        "-sku": "-sku",
        "price_low": "regular_price",
        "price_high": "-regular_price",
        "stock_low": "stock_quantity",
    }

    def get_queryset(self):
        qs = Product.objects.select_related("category", "category__parent").prefetch_related(
            "metal_colours", "tags", "images", "variations")
        g = self.request.GET
        if q := g.get("q", "").strip():
            qs = qs.filter(Q(name__icontains=q) | Q(sku__icontains=q) | Q(short_description__icontains=q)
                           | Q(brand__icontains=q) | Q(tags__name__icontains=q) | Q(variations__sku__icontains=q)).distinct()
        if cat := g.get("category"):
            if cat.isdigit():  # a category includes its subcategories
                qs = qs.filter(Q(category_id=cat) | Q(category__parent_id=cat))
        if g.get("type") in {"simple", "variable"}:
            qs = qs.filter(product_type=g["type"])
        status = g.get("status")
        if status == "active":
            qs = qs.filter(is_active=True)
        elif status == "inactive":
            qs = qs.filter(is_active=False)
        if brand := g.get("brand", "").strip():
            qs = qs.filter(brand__iexact=brand)
        flag = g.get("flag")
        if flag in {"is_featured", "is_new_arrival", "is_best_seller"}:
            qs = qs.filter(**{flag: True})
        stock = g.get("stock")
        if stock == "out":
            qs = qs.filter(stock_quantity=0)
        elif stock == "low":
            qs = qs.filter(stock_quantity__gt=0, stock_quantity__lte=LOW_STOCK_LEVEL)
        elif stock == "in":
            qs = qs.filter(stock_quantity__gt=LOW_STOCK_LEVEL)
        elif stock == "instock":
            qs = qs.filter(stock_quantity__gt=0)
        elif stock == "outofstock":
            qs = qs.filter(stock_quantity=0, made_to_order=False)
        elif stock == "backorder":
            qs = qs.filter(stock_quantity=0, made_to_order=True)
        return qs.order_by(self.SORTS.get(g.get("sort"), "-created_at"))

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)
        status_params = params.copy()
        status_params.pop("status", None)
        sort_params = params.copy()
        sort_params.pop("sort", None)
        ctx.update(
            categories=Category.objects.all(),
            brands=Product.objects.exclude(brand="").order_by("brand").values_list("brand", flat=True).distinct(),
            filters=self.request.GET,
            querystring=params.urlencode(),
            status_querystring=status_params.urlencode(),
            sort_querystring=sort_params.urlencode(),
            total=Product.objects.count(),
            count_published=Product.objects.filter(is_active=True).count(),
            count_drafts=Product.objects.filter(is_active=False).count(),
        )
        return ctx


class ProductBulkView(StaffRequiredMixin, View):
    """Bulk actions of the product table (WooCommerce): publish, draft, featured on/off, delete."""

    ACTIONS = {"publish": ("is_active", True), "draft": ("is_active", False),
               "feature": ("is_featured", True), "unfeature": ("is_featured", False)}

    def post(self, request):
        ids = [int(i) for i in request.POST.getlist("ids") if i.isdigit()]
        action = request.POST.get("action") or request.POST.get("action2", "")  # top or bottom "Bulk actions"
        next_url = request.POST.get("next", "")
        back = redirect(next_url if next_url.startswith("/dashboard/") else "dashboard:product_list")
        products = Product.objects.filter(pk__in=ids)
        if not ids or not products.exists():
            messages.error(request, "Tick at least one product first.")
            return back
        if action in self.ACTIONS:
            field, value = self.ACTIONS[action]
            if action == "publish":  # variable products without an enabled variation can't go live
                has_variation = ProductVariation.objects.filter(product=OuterRef("pk"), is_active=True)
                blocked = products.filter(product_type=Product.ProductType.VARIABLE).exclude(Exists(has_variation))
                names = list(blocked.values_list("name", flat=True))
                products = products.exclude(pk__in=blocked.values("pk"))
                if names:
                    messages.error(request, "Not published (a variable product needs at least one enabled variation "
                                            "first): " + ", ".join(names))
            n = products.update(**{field: value}, updated_at=timezone.now())
            messages.success(request, f"{n} product(s) updated.")
        elif action == "delete":
            kept, deleted = [], 0
            with transaction.atomic():
                for product in products:
                    if product.reviews.exists():  # reviews are never deleted by a bulk action
                        kept.append(product.name)
                        continue
                    for img in product.images.all():
                        img.delete()
                    image = product.main_image.name
                    product.delete()
                    delete_file(image)
                    deleted += 1
            messages.success(request, f"{deleted} product(s) deleted.")
            if kept:
                messages.warning(request, "Kept because customers reviewed them (hide them instead with "
                                          "“Move to draft”): " + ", ".join(kept))
        else:
            messages.error(request, "Choose a bulk action.")
        return back


class ProductFormView(StaffRequiredMixin, View):
    """One view for both 'Add product' and 'Edit product'."""

    template_name = "dashboard/products/form.html"

    def get_object(self):
        pk = self.kwargs.get("pk")
        return get_object_or_404(Product, pk=pk) if pk else Product()

    # ---- WooCommerce-style variations: attributes + variation rows on the product page itself ----
    @staticmethod
    def all_attributes():
        return list(Attribute.objects.filter(is_active=True).prefetch_related("values"))

    def variation_formset(self, product, data=None, files=None, selected_ids=None, product_sku="", for_variations=None):
        attributes = self.all_attributes()
        if selected_ids is None:
            selected_ids = set(product.variation_values.values_list("pk", flat=True)) if product.pk else set()
        if for_variations is None:
            for_variations = self.used_for_variations(product)
        used = {a.pk for a in attributes for v in a.values.all() if v.pk in selected_ids and a.pk in for_variations}
        return VariationFormSet(
            data, files, instance=product, prefix="variations",
            queryset=product.variations.prefetch_related("attribute_values") if product.pk else ProductVariation.objects.none(),
            form_kwargs={"attributes": attributes, "used_attribute_ids": used, "product_sku": product_sku or product.sku})

    def used_for_variations(self, product):
        """Attribute ids ticked “Used for variations” (WooCommerce). New products: every attribute."""
        if not product.pk or not product.variation_values.exists():
            return {a.pk for a in self.all_attributes()}
        # Attributes not set up on this product yet start switched on (as in WooCommerce); attributes with ticked
        # values but not used for variations are information only.
        configured = set(product.variation_values.values_list("attribute_id", flat=True))
        used = set(product.variation_attributes.values_list("pk", flat=True))
        return used | {a.pk for a in self.all_attributes() if a.pk not in configured}

    def render_form(self, form, formset, product, variation_formset=None, for_variations=None):
        attributes = self.all_attributes()
        if for_variations is None:
            for_variations = self.used_for_variations(product)
        if variation_formset is None:
            variation_formset = self.variation_formset(product, for_variations=for_variations)
        selected = {int(v) for v in (form["variation_values"].value() or []) if str(v).isdigit()}
        hidden = set(product.hidden_attributes.values_list("pk", flat=True)) if product.pk else set()
        if self.request.method == "POST" and "attr_visibility" in self.request.POST:
            hidden = {a.pk for a in attributes} - {int(v) for v in self.request.POST.getlist("visible_attr") if v.isdigit()}
        attribute_data = [{"id": a.pk, "name": a.name,
                           "values": [{"id": v.pk, "label": v.value, "selected": v.pk in selected} for v in a.values.all()]}
                          for a in attributes]
        return render(self.request, self.template_name, {
            "form": form,
            "formset": formset,
            "variation_formset": variation_formset,
            # WooCommerce: only the attributes added to this product are shown; the others are in “Add global attribute”
            "attribute_groups": [{"attribute": a, "values": a.values.all(), "selected": selected,
                                  "for_variations": a.pk in for_variations, "visible": a.pk not in hidden,
                                  "on_product": any(v.pk in selected for v in a.values.all())} for a in attributes],
            "attribute_data": attribute_data,
            "product": product,
            "is_edit": bool(product.pk),
            "colours_without_photos": self.colours_without_photos(product),
            "colour_groups": self.colour_groups(product),
        })

    @staticmethod
    def colour_groups(product):
        from .views_gallery import colour_groups, load_product  # imports this module
        return colour_groups(load_product(product.pk)) if product.pk else []

    @staticmethod
    def colours_without_photos(product):
        """Colours shown on the product page that have no photos of their own (so clicking them changes nothing)."""
        if not product.pk:
            return []
        from apps.products.media import colour_key, product_media
        if product.is_variable:
            names = []
            for var in product.variations.filter(is_active=True).prefetch_related("attribute_values__attribute"):
                names += [v.value for v in var.attribute_values.all()
                          if v.attribute.display == "swatches" and v.value not in names]
        else:
            names = [c.name for c in product.metal_colours.all() if c.is_active]
        if len(names) < 2:
            return []
        have = product_media(product)["colours"]
        return [n for n in names if colour_key(n) not in have]

    def get(self, request, *args, **kwargs):
        product = self.get_object()
        initial = {} if product.pk else {"is_active": True}
        return self.render_form(
            ProductForm(instance=product, initial=initial),
            ProductImageFormSet(instance=product, prefix="images"),
            product,
        )

    @staticmethod
    def typed_values(post):
        """New attribute values typed on the page ("Gold | Silver"), and a new custom attribute."""
        new = {}
        for key, text in post.items():
            if key.startswith("new_values_") and key[11:].isdigit():
                names = [n.strip() for n in text.replace(",", "|").split("|") if n.strip()]
                if names:
                    new[int(key[11:])] = names
        custom = (post.get("custom_attr_name", "").strip(),
                  [n.strip() for n in post.get("custom_attr_values", "").replace(",", "|").split("|") if n.strip()])
        return new, custom

    def post(self, request, *args, **kwargs):
        product = self.get_object()
        is_new = product.pk is None
        form = ProductForm(request.POST, request.FILES, instance=product)
        formset = ProductImageFormSet(request.POST, request.FILES, instance=product, prefix="images")
        variable = request.POST.get("product_type") == Product.ProductType.VARIABLE
        selected_ids = {int(v) for v in request.POST.getlist("variation_values") if v.isdigit()}
        # “Used for variations” ticks; none sent (e.g. an older form) = every attribute is used, as by default
        for_variations = {int(v) for v in request.POST.getlist("variation_attr") if v.isdigit()} or {
            a.pk for a in self.all_attributes()}
        variation_formset = self.variation_formset(product, request.POST if variable else None, request.FILES,
                                                   selected_ids, request.POST.get("sku", "").strip().upper(),
                                                   for_variations)
        generate = variable and "generate_variations" in request.POST
        generate_price = None
        if generate:
            try:
                generate_price = Decimal(request.POST.get("generate_price", "").replace("£", "").replace(",", "").strip())
            except InvalidOperation:
                generate_price = None
            if generate_price is None or generate_price <= 0:
                form.add_error(None, "To generate variations, enter the price for the new variations (more than £0).")
        valid = form.is_valid() & formset.is_valid()
        if variable:
            valid &= variation_formset.is_valid()
        if not valid or (generate and generate_price is None) or form.errors:
            report_form_errors(request, form, formset, variation_formset if variable else None)
            return self.render_form(form, formset, product, variation_formset, for_variations)

        draft = "save_draft" in request.POST
        created = deleted_variations = 0
        unpublished = False
        with transaction.atomic():
            if draft:
                form.instance.is_active = False
            elif "publish" in request.POST:  # Publish / Update (WooCommerce)
                form.instance.is_active = True
            product = form.save()  # saves the product, its colours/sizes and the ticked attribute values
            form.save_tags(product)
            # Attributes work for both types (WooCommerce): simple products show them as information.
            new_values, (custom_name, custom_values) = self.typed_values(request.POST)
            if custom_name and custom_values:
                attribute = Attribute.objects.filter(name__iexact=custom_name).first() or \
                    Attribute.objects.create(name=custom_name, display=Attribute.Display.BUTTONS,
                                             sort_order=Attribute.objects.count())
                new_values.setdefault(attribute.pk, []).extend(custom_values)
                for_variations.add(attribute.pk)  # a new attribute is used for variations by default
            for attribute_id, names in new_values.items():
                attribute = Attribute.objects.filter(pk=attribute_id).first()
                if attribute is None:
                    continue
                for name in names:
                    value = attribute.values.filter(value__iexact=name).first() or AttributeValue.objects.create(
                        attribute=attribute, value=name[:60], sort_order=attribute.values.count())
                    product.variation_values.add(value)
            if "attr_visibility" in request.POST:  # “Visible on the product page” ticks
                visible = {int(v) for v in request.POST.getlist("visible_attr") if v.isdigit()}
                product.hidden_attributes.set([a for a in Attribute.objects.all() if a.pk not in visible])
            if not product.is_variable:
                product.variation_attributes.clear()
            if product.is_variable:
                variation_formset.instance = product
                variation_formset.save()
                deleted_variations = len(variation_formset.deleted_objects)
                ids = [int(v) for v in request.POST.getlist("delete_variation_image") if v.isdigit()]
                for photo in VariationImage.objects.filter(pk__in=ids, variation__product=product):
                    image = photo.image.name
                    photo.delete()
                    delete_file(image)
                arrange_variation_galleries(product, request.POST)
                # Values still used by variations stay ticked; say so, so it is clear why those variations remain.
                in_use = AttributeValue.objects.filter(variations__product=product).distinct()
                unticked = [v for v in in_use if v.pk not in selected_ids]
                if unticked and "generate_variations" not in request.POST:
                    names = ", ".join(sorted({v.value for v in unticked}))
                    messages.warning(request, f"{names} stayed ticked because variations still use "
                                              f"{'it' if len(unticked) == 1 else 'them'}. To remove "
                                              f"{'it' if len(unticked) == 1 else 'them'}, delete those variations "
                                              "first (tick them, then Bulk actions › Delete selected variations).")
                product.variation_values.add(*in_use)
                ticked = Attribute.objects.filter(values__in=product.variation_values.all()).distinct()
                used = [a for a in ticked if a.pk in for_variations or not for_variations
                        or product.variations.filter(attribute_values__attribute=a).exists()]
                product.variation_attributes.set(used)
                if generate:
                    created = generate_variations(product, generate_price)
                product.sync_from_variations()
                # A variable product is sold through its variations: without an enabled one it can't go live.
                if product.is_active and not product.variations.filter(is_active=True).exists():
                    Product.objects.filter(pk=product.pk).update(is_active=False)
                    product.is_active = False
                    unpublished = True
            formset.instance = product
            replaced = []
            for f in formset.forms:  # “Replace”: remember the old file so it can be removed after saving
                if f.instance.pk and "image" in f.changed_data:
                    old = type(f.instance).objects.get(pk=f.instance.pk).image
                    replaced.append((old.storage, old.name))
            formset.save()  # updates/deletes existing gallery images
            for storage, name in replaced:
                transaction.on_commit(lambda s=storage, n=name: s.delete(n))
            colour = form.cleaned_data.get("gallery_colour")
            next_order = (product.images.aggregate(m=Max("sort_order"))["m"] or 0) + 1
            for i, upload in enumerate(form.cleaned_data.get("gallery_upload") or []):
                ProductImage.objects.create(
                    product=product, metal_colour=colour, image=upload, sort_order=next_order + i
                )

        state = "saved as a draft (hidden from customers)" if draft else ("created" if is_new else "updated")
        messages.success(request, f"“{product.name}” was {state}.")
        if unpublished:
            messages.error(request, f"“{product.name}” was kept as a draft (hidden from customers): a variable product "
                                    "needs at least one enabled variation before it can be published. Add variations "
                                    "in Product data › Variations, then click Publish.")
        elif product.is_variable and product.is_active and not product.in_stock:
            messages.warning(request, "None of this product's variations can be bought right now (all are out of "
                                      "stock or set to “Not available”). Customers can see it but can't add it to the bag.")
        if deleted_variations:
            messages.success(request, f"{deleted_variations} variation(s) deleted.")
        if generate:
            messages.info(request, f"{created} new variation(s) generated and saved." if created else
                          "Every combination already exists — no new variations were needed.")
            return redirect(reverse("dashboard:product_edit", args=[product.pk]) + "#variations")
        if product.is_variable and not product.variations.exists():
            messages.info(request, "Next step: in Variations, click “Generate variations”, set the prices "
                                   "(Bulk actions › Set regular prices) and save. Until then customers can't buy it.")
            return redirect(reverse("dashboard:product_edit", args=[product.pk]) + "#product-data")
        if "save_continue" in request.POST or "publish" in request.POST or draft:  # stay on the product, like WooCommerce
            return redirect(reverse("dashboard:product_edit", args=[product.pk]) + ("#product-data" if product.is_variable else ""))
        return redirect("dashboard:product_list")


def arrange_variation_galleries(product, post):
    """Variation galleries (WooCommerce style): drag order (vimg_sort_<photo id>) and “Make primary”
    (vimg_primary_<variation id> = photo id): the chosen photo becomes the variation image and the previous
    variation image moves into the gallery, so no file is ever lost."""
    photos = {p.pk: p for p in VariationImage.objects.filter(variation__product=product)}
    for key, value in post.items():
        if key.startswith("vimg_sort_") and key[10:].isdigit() and value.isdigit():
            photo = photos.get(int(key[10:]))
            if photo and photo.sort_order != int(value):
                photo.sort_order = int(value)
                photo.save(update_fields=["sort_order"])
    for key, value in post.items():
        if not (key.startswith("vimg_primary_") and key[13:].isdigit() and value.isdigit()):
            continue
        photo = photos.get(int(value))
        if photo is None or photo.variation_id != int(key[13:]):
            continue
        variation = photo.variation
        previous = variation.image.name if variation.image else ""
        variation.image.name = photo.image.name
        variation.save(update_fields=["image"])
        if previous:
            photo.image.name = previous
            photo.save(update_fields=["image"])
        else:
            photo.delete()  # the file now belongs to the variation image


MAX_GENERATED = 200


def generate_variations(product, price):
    """WooCommerce “Generate variations”: one database record per missing combination of the values ticked for
    the attributes used for variations. Returns how many were created."""
    from itertools import product as combinations

    groups = []
    for attribute in product.variation_attributes.filter(is_active=True).order_by("sort_order", "name"):
        values = [v for v in product.variation_values.filter(attribute=attribute).order_by("sort_order", "value")]
        if values:
            groups.append(values)
    if not groups:
        return 0
    existing = {frozenset(v.attribute_values.values_list("pk", flat=True)) for v in product.variations.all()}
    created = 0
    order = (product.variations.aggregate(m=Max("sort_order"))["m"] or 0) + 1
    for combo in combinations(*groups):
        key = frozenset(v.pk for v in combo)
        if key in existing:
            continue
        if created >= MAX_GENERATED:
            break
        variation = ProductVariation.objects.create(
            product=product, sku=unique_variation_sku(product.sku, combo), regular_price=price,
            availability=ProductVariation.Availability.MADE_TO_ORDER, sort_order=order + created, is_active=True)
        variation.attribute_values.set(combo)
        existing.add(key)
        created += 1
    return created


class ProductDuplicateView(StaffRequiredMixin, View):
    """WooCommerce “Duplicate”: a hidden copy with all details, photos (copied files) and variations."""

    def post(self, request, pk):
        from django.core.files.base import ContentFile

        original = get_object_or_404(Product, pk=pk)

        def copy_file(field):
            if not field:
                return None
            try:
                field.open("rb")
                data = field.read()
                field.close()
            except (FileNotFoundError, OSError, ValueError):
                return None
            return ContentFile(data, name=field.name.rsplit("/", 1)[-1])

        def free_sku(base):
            sku, n = f"{base}-COPY"[:60], 2
            while Product.objects.filter(sku__iexact=sku).exists() or ProductVariation.objects.filter(sku__iexact=sku).exists():
                sku, n = f"{base}-COPY{n}"[:60], n + 1
            return sku

        with transaction.atomic():
            copy = Product.objects.get(pk=pk)
            copy.pk = copy.id = None
            copy._state.adding = True
            copy.name = f"{original.name} (copy)"[:200]
            copy.slug = ""
            copy.sku = free_sku(original.sku)
            copy.is_active = False
            copy.main_image = copy_file(original.main_image)
            copy.save()
            for m2m in ("metal_colours", "ring_sizes", "tags", "stone_options", "variation_values", "variation_attributes"):
                getattr(copy, m2m).set(getattr(original, m2m).all())
            for img in original.images.all():
                new = copy_file(img.image)
                if new:
                    ProductImage.objects.create(product=copy, image=new, metal_colour=img.metal_colour, alt_text=img.alt_text,
                                                sort_order=img.sort_order, is_featured=img.is_featured)
            for v in original.variations.prefetch_related("attribute_values", "gallery_images"):
                nv = ProductVariation.objects.create(
                    product=copy, name=v.name, sku=free_sku(v.sku), regular_price=v.regular_price, sale_price=v.sale_price,
                    sale_start=v.sale_start, sale_end=v.sale_end, stock_quantity=v.stock_quantity,
                    availability=v.availability, image=copy_file(v.image), description=v.description, weight=v.weight,
                    dimensions=v.dimensions, sort_order=v.sort_order, is_active=v.is_active)
                nv.attribute_values.set(v.attribute_values.all())
                for g in v.gallery_images.all():
                    new = copy_file(g.image)
                    if new:
                        VariationImage.objects.create(variation=nv, image=new, alt_text=g.alt_text, sort_order=g.sort_order)
        messages.success(request, f"Copy created: “{copy.name}”. It is hidden until you publish it.")
        return redirect("dashboard:product_edit", pk=copy.pk)


class ProductDeleteView(StaffRequiredMixin, DeleteView):
    model = Product
    template_name = "dashboard/confirm_delete.html"
    success_url = reverse_lazy("dashboard:product_list")
    extra_context = {"object_type": "product", "cancel_url": reverse_lazy("dashboard:product_list")}

    def form_valid(self, form):
        product = self.get_object()
        name = product.name
        with transaction.atomic():
            for img in product.images.all():
                img.delete()  # removes the files from media/ as well
            image = product.main_image.name
            product.delete()
            delete_file(image)
        messages.success(self.request, f"“{name}” was deleted.")
        return redirect(self.success_url)


class ProductToggleView(StaffRequiredMixin, View):
    """Quick on/off switches in the product table (Active, Featured)."""

    ALLOWED = {"is_active", "is_featured", "is_new_arrival", "is_best_seller"}

    def post(self, request, pk, field):
        if field not in self.ALLOWED:
            raise Http404
        product = get_object_or_404(Product, pk=pk)
        setattr(product, field, not getattr(product, field))
        product.save(update_fields=[field, "updated_at"])
        label = field.replace("is_", "").replace("_", " ")
        messages.success(request, f"{product.name}: {label} {'on' if getattr(product, field) else 'off'}.")
        next_url = request.POST.get("next", "")
        if next_url.startswith("/dashboard/"):
            return redirect(next_url)
        return redirect("dashboard:product_list")


