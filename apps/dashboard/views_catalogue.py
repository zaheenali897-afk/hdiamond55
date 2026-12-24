"""Dashboard: variation attributes, product variations and review management."""
from django.contrib import messages

from apps.dashboard.form_errors import report_form_errors
from django.db import transaction
from django.db.models import Count, ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import ListView

from apps.products.models import Attribute, Product, ProductVariation, Review
from apps.website.media_files import delete_file

from .forms import AdminReviewForm, AttributeForm, AttributeValueFormSet, ReviewStatusForm, VariationForm
from .views import StaffPermissionMixin, StaffRequiredMixin


# --------------------------------------------------------------------------
# Attributes
# --------------------------------------------------------------------------
class AttributeListView(StaffRequiredMixin, ListView):
    template_name = "dashboard/attributes/list.html"
    context_object_name = "attributes"

    def get_queryset(self):
        return Attribute.objects.prefetch_related("values").annotate(n_products=Count("products", distinct=True))


class DiamondShapesView(StaffRequiredMixin, View):
    """“Diamond shapes” in the menu: shapes are the values of the attribute marked “Use as Diamond shapes”."""

    def get(self, request):
        from apps.products.models import AttributeValue, DiamondShape, Product
        from apps.products.shapes import sync_diamond_shapes
        attribute = Attribute.objects.filter(is_diamond_shape=True).order_by("sort_order", "pk").first()
        if attribute is None:
            attribute, _, _ = sync_diamond_shapes(Attribute, AttributeValue, DiamondShape, Product)
        if attribute is None:
            messages.info(request, "Create an attribute for your diamond shapes (e.g. “Diamond Shape”), add the shapes "
                                   "with their pictures and tick “Use as Diamond shapes”.")
            return redirect("dashboard:attribute_add")
        return redirect("dashboard:attribute_edit", pk=attribute.pk)


class AttributeFormView(StaffRequiredMixin, View):
    template_name = "dashboard/attributes/form.html"

    def get_object(self):
        pk = self.kwargs.get("pk")
        return get_object_or_404(Attribute, pk=pk) if pk else Attribute()

    def render_form(self, form, formset, obj):
        return render(self.request, self.template_name, {"form": form, "formset": formset, "object": obj})

    def get(self, request, pk=None):
        obj = self.get_object()
        return self.render_form(AttributeForm(instance=obj), AttributeValueFormSet(instance=obj, prefix="values"), obj)

    def post(self, request, pk=None):
        obj = self.get_object()
        is_new = obj.pk is None
        form = AttributeForm(request.POST, instance=obj)
        formset = AttributeValueFormSet(request.POST, request.FILES, instance=obj, prefix="values")
        if not (form.is_valid() and formset.is_valid()):
            report_form_errors(request, form, formset)
            return self.render_form(form, formset, obj)
        try:
            with transaction.atomic():
                obj = form.save()
                formset.instance = obj
                formset.save()
        except ProtectedError:
            messages.error(request, "A value you tried to delete is used by a variation. Remove it from those variations first.")
            return redirect("dashboard:attribute_edit", pk=obj.pk)
        messages.success(request, f"Attribute “{obj.name}” {'created' if is_new else 'saved'}.")
        if "save_continue" in request.POST:
            return redirect("dashboard:attribute_edit", pk=obj.pk)
        return redirect("dashboard:attribute_list")


class AttributeDeleteView(StaffRequiredMixin, View):
    def get(self, request, pk):
        obj = get_object_or_404(Attribute, pk=pk)
        used = ProductVariation.objects.filter(attribute_values__attribute=obj).distinct().count()
        return render(request, "dashboard/confirm_delete.html", {
            "object": obj, "object_type": "attribute", "cancel_url": reverse("dashboard:attribute_list"),
            "note": f"Its values will be removed from {used} variation(s)." if used else "It is not used by any variation."})

    def post(self, request, pk):
        obj = get_object_or_404(Attribute, pk=pk)
        name = obj.name
        affected = list(Product.objects.filter(variations__attribute_values__attribute=obj).distinct())
        obj.delete()
        for product in affected:
            product.sync_from_variations()
        messages.success(request, f"Attribute “{name}” deleted.")
        return redirect("dashboard:attribute_list")


# --------------------------------------------------------------------------
# Variations (always belong to one variable product)
# --------------------------------------------------------------------------
class VariationMixin(StaffRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        self.product = get_object_or_404(Product, pk=kwargs["product_pk"])
        return super().dispatch(request, *args, **kwargs)

    def back(self):
        return redirect(reverse("dashboard:product_edit", args=[self.product.pk]) + "#variations")


class VariationListView(StaffRequiredMixin, ListView):
    """Every variation of every variable product, with search and stock filters."""

    template_name = "dashboard/products/variation_list.html"
    context_object_name = "variations"
    paginate_by = 30

    def get_queryset(self):
        qs = ProductVariation.objects.select_related("product").prefetch_related("attribute_values__attribute")
        g = self.request.GET
        if q := g.get("q", "").strip():
            qs = qs.filter(Q(sku__icontains=q) | Q(product__name__icontains=q) | Q(attribute_values__value__icontains=q)).distinct()
        stock = g.get("stock")
        if stock == "out":
            qs = qs.filter(stock_quantity=0, availability=ProductVariation.Availability.STOCK)
        elif stock == "low":
            qs = qs.filter(stock_quantity__gt=0, stock_quantity__lte=3)
        if g.get("status") == "inactive":
            qs = qs.filter(is_active=False)
        elif g.get("status") == "active":
            qs = qs.filter(is_active=True)
        return qs.order_by("product__name", "sort_order", "id")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)
        ctx.update(filters=self.request.GET, querystring=params.urlencode(),
                   variable_products=Product.objects.filter(product_type=Product.ProductType.VARIABLE).order_by("name"))
        return ctx


class VariationFormView(VariationMixin, View):
    template_name = "dashboard/products/variation_form.html"

    def get_object(self):
        pk = self.kwargs.get("pk")
        if pk:
            return get_object_or_404(ProductVariation, pk=pk, product=self.product)
        return ProductVariation(product=self.product)

    def render_form(self, form, obj):
        return render(self.request, self.template_name, {"form": form, "object": obj, "product": self.product})

    def get(self, request, product_pk, pk=None):
        if not self.product.is_variable:
            messages.error(request, "Variations can only be added to a variable product. Change its product type first.")
            return self.back()
        obj = self.get_object()
        initial = {}
        copy_from = request.GET.get("copy")
        if not obj.pk and copy_from and copy_from.isdigit():
            source = self.product.variations.filter(pk=copy_from).first()
            if source:  # start from an existing variation's prices/stock (you still choose the options and SKU)
                initial = {"regular_price": source.regular_price, "sale_price": source.sale_price,
                           "stock_quantity": source.stock_quantity, "availability": source.availability}
        return self.render_form(VariationForm(instance=obj, product=self.product, initial=initial), obj)

    def post(self, request, product_pk, pk=None):
        obj = self.get_object()
        is_new = obj.pk is None
        form = VariationForm(request.POST, request.FILES, instance=obj, product=self.product)
        if not form.is_valid():
            report_form_errors(request, form)
            return self.render_form(form, obj)
        with transaction.atomic():
            obj = form.save()
        messages.success(request, f"Variation {obj.sku} {'added' if is_new else 'saved'}.")
        if "save_add" in request.POST:
            return redirect(reverse("dashboard:variation_add", args=[self.product.pk]) + f"?copy={obj.pk}")
        return self.back()


class VariationDeleteView(VariationMixin, View):
    def get(self, request, product_pk, pk):
        obj = get_object_or_404(ProductVariation, pk=pk, product=self.product)
        return render(request, "dashboard/confirm_delete.html", {
            "object": obj, "object_type": "variation",
            "cancel_url": reverse("dashboard:product_edit", args=[self.product.pk]),
            "note": "Past orders keep their copy of the variation's name, SKU and price."})

    def post(self, request, product_pk, pk):
        obj = get_object_or_404(ProductVariation, pk=pk, product=self.product)
        sku = obj.sku
        image = obj.image.name
        obj.delete()
        delete_file(image)
        self.product.sync_from_variations()
        messages.success(request, f"Variation {sku} deleted.")
        return self.back()


class VariationToggleView(VariationMixin, View):
    def post(self, request, product_pk, pk):
        obj = get_object_or_404(ProductVariation, pk=pk, product=self.product)
        obj.is_active = not obj.is_active
        obj.save(update_fields=["is_active", "updated_at"])
        self.product.sync_from_variations()
        messages.success(request, f"Variation {obj.sku} {'activated' if obj.is_active else 'deactivated'}.")
        return self.back()


class VariationStockView(VariationMixin, View):
    """Quick stock update for all variations from the product page table."""

    def post(self, request, product_pk):
        changed = 0
        for variation in self.product.variations.all():
            raw = request.POST.get(f"stock_{variation.pk}")
            if raw is None or raw == "":
                continue
            try:
                value = int(raw)
            except ValueError:
                messages.error(request, f"Stock for {variation.sku} must be a whole number.")
                return self.back()
            if value < 0:
                messages.error(request, f"Stock for {variation.sku} cannot be negative.")
                return self.back()
            if value != variation.stock_quantity:
                variation.stock_quantity = value
                variation.save(update_fields=["stock_quantity", "updated_at"])
                changed += 1
        self.product.sync_from_variations()
        messages.success(request, f"Stock updated for {changed} variation(s).")
        return self.back()


# --------------------------------------------------------------------------
# Reviews
# --------------------------------------------------------------------------
class ReviewListView(StaffRequiredMixin, ListView):
    template_name = "dashboard/reviews/list.html"
    context_object_name = "reviews"
    paginate_by = 25

    def get_queryset(self):
        qs = Review.objects.select_related("product", "user")
        g = self.request.GET
        if q := g.get("q", "").strip():
            qs = qs.filter(Q(title__icontains=q) | Q(body__icontains=q) | Q(name__icontains=q) | Q(email__icontains=q)
                           | Q(product__name__icontains=q) | Q(user__email__icontains=q))
        if g.get("status") in Review.Status.values:
            qs = qs.filter(status=g["status"])
        if g.get("source") in Review.Source.values:
            qs = qs.filter(source=g["source"])
        if g.get("rating", "").isdigit():
            qs = qs.filter(rating=int(g["rating"]))
        return qs.order_by("-created_at")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)
        counts = dict(Review.objects.values_list("status").annotate(n=Count("id")))
        ctx.update(filters=self.request.GET, querystring=params.urlencode(), statuses=Review.Status.choices,
                   sources=Review.Source.choices, counts=counts)
        return ctx


class ReviewFormView(StaffRequiredMixin, View):
    """Add a review by hand (admin-entered), or edit one. For customer reviews only the status can change —
    staff never rewrite a customer's words."""

    template_name = "dashboard/reviews/form.html"

    def get_object(self):
        pk = self.kwargs.get("pk")
        return get_object_or_404(Review, pk=pk) if pk else Review(source=Review.Source.ADMIN, status=Review.Status.APPROVED)

    def form_class(self, obj):
        return AdminReviewForm if obj.source == Review.Source.ADMIN else ReviewStatusForm

    def render_form(self, form, obj):
        return render(self.request, self.template_name, {"form": form, "object": obj})

    def get(self, request, pk=None):
        obj = self.get_object()
        initial = {}
        if not obj.pk and request.GET.get("product", "").isdigit():
            initial["product"] = request.GET["product"]
        return self.render_form(self.form_class(obj)(instance=obj, initial=initial), obj)

    def post(self, request, pk=None):
        obj = self.get_object()
        is_new = obj.pk is None
        form = self.form_class(obj)(request.POST, request.FILES, instance=obj)
        if not form.is_valid():
            report_form_errors(request, form)
            return self.render_form(form, obj)
        review = form.save(commit=False)
        if is_new:
            review.source, review.created_by = Review.Source.ADMIN, request.user
        review.save()
        messages.success(request, f"Review {'added' if is_new else 'saved'}.")
        return redirect("dashboard:review_list")


class ReviewStatusView(StaffRequiredMixin, View):
    """One-click Approve / Reject / Pending from the list."""

    def post(self, request, pk, status):
        if status not in Review.Status.values:
            messages.error(request, "Unknown status.")
            return redirect("dashboard:review_list")
        review = get_object_or_404(Review, pk=pk)
        review.status = status
        review.save(update_fields=["status", "updated_at"])
        messages.success(request, f"Review “{review.title}” is now {review.get_status_display().lower()}.")
        nxt = request.POST.get("next", "")
        return redirect(nxt if nxt.startswith("/dashboard/") else reverse("dashboard:review_list"))


class ReviewDeleteView(StaffPermissionMixin, View):
    permission_required = "products.delete_review"

    def get(self, request, pk):
        obj = get_object_or_404(Review, pk=pk)
        return render(request, "dashboard/confirm_delete.html", {
            "object": obj, "object_type": "review", "cancel_url": reverse("dashboard:review_list")})

    def post(self, request, pk):
        obj = get_object_or_404(Review, pk=pk)
        obj.delete()
        messages.success(request, "Review deleted.")
        return redirect("dashboard:review_list")
