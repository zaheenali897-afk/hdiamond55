import hashlib
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib import messages
from django.db.models import Avg, Count, Q
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.views.generic import DetailView, ListView

from apps.customers.throttle import client_ip
from apps.dashboard.owner import can_use_admin
from .forms import AddToCartForm, ReviewForm
from .models import Category, MetalColour, Product, ProductVariation, Review, Tag
from .shapes import shape_values
from .stone_filters import GROUPS, LABELS, STONE_PARAMS, apply_filter, apply_label


class ShopView(ListView):
    """Product listing: /shop/ and /shop/category/<slug>/ with search, filters and sorting."""

    template_name = "products/shop.html"
    context_object_name = "products"
    paginate_by = 12
    SORTS = {
        "featured": ("-is_featured", "-created_at"),
        "newest": ("-created_at",),
        "price_low": ("regular_price",),
        "price_high": ("-regular_price",),
        "name": ("name",),
    }

    def get_category(self):
        slug = self.kwargs.get("slug")
        return get_object_or_404(Category, slug=slug, is_active=True) if slug else None

    def get_filters(self):
        """The filters in use (a QueryDict). A menu collection adds its own (apps/megamenu/views.py)."""
        return self.request.GET.copy()

    def get_queryset(self):
        qs = Product.objects.active().select_related("category").prefetch_related("metal_colours", "images")
        self.category = self.get_category()
        self.filters = g = self.get_filters()
        if self.category:
            qs = qs.filter(Q(category=self.category) | Q(category__parent=self.category)
                           | Q(category__parent__parent=self.category))
        if q := g.get("q", "").strip():
            qs = qs.filter(Q(name__icontains=q) | Q(sku__icontains=q) | Q(short_description__icontains=q)
                           | Q(description__icontains=q) | Q(category__name__icontains=q))
        # Shape, gemstone, stone colour, diamond type and style (see stone_filters.py)
        for param in GROUPS:
            if value := g.get(param):
                qs = apply_filter(qs, param, value)
        if tag := g.get("tag"):
            qs = qs.filter(tags__slug=tag)
        # The metal colour filter also matches variable products whose variations use a value with the same name.
        if colour := g.get("colour"):
            qs = qs.filter(Q(metal_colours__slug=colour) | Q(variations__is_active=True, variations__attribute_values__slug=colour))
        for key, lookup in (("min_price", "regular_price__gte"), ("max_price", "regular_price__lte")):
            try:
                if g.get(key):
                    qs = qs.filter(**{lookup: Decimal(g[key])})
            except InvalidOperation:
                pass
        label = g.get("label")
        if label == "new":
            qs = qs.filter(is_new_arrival=True)
        elif label == "best":
            qs = qs.filter(is_best_seller=True)
        elif label == "sale":
            qs = qs.filter(sale_price__isnull=False)
        elif label:
            qs = apply_label(qs, label)
        if g.get("in_stock"):
            qs = qs.filter(Q(stock_quantity__gt=0) | Q(product_type="simple", made_to_order=True) | Q(variations__is_active=True,
                           variations__availability=ProductVariation.Availability.MADE_TO_ORDER))
        return qs.distinct().order_by(*self.SORTS.get(g.get("sort"), self.SORTS["featured"]))

    def active_filters(self, shapes, stone_groups, colours):
        """The filters in use as removable labels: [{"name": "Round", "remove_url": …}]."""
        names = {"shape": {s.slug: s.name for s in shapes}, "colour": {c.slug: c.name for c in colours}, "label": LABELS}
        names |= {group.param: {v.slug: v.value for v in values} for group, values in stone_groups}
        base = reverse("products:category", args=[self.category.slug]) if self.category else reverse("products:shop")
        found = []
        for param in ["q", *names, "tag", "min_price", "max_price", "in_stock"]:
            value = self.filters.get(param, "").strip()
            if not value:
                continue
            text = names.get(param, {}).get(value, value)
            if param == "tag":
                text = Tag.objects.filter(slug=value).values_list("name", flat=True).first() or value
            text = {"q": f"“{value}”", "min_price": f"From £{value}", "max_price": f"Up to £{value}",
                    "in_stock": "In stock"}.get(param, text)
            rest = self.filters.copy()
            rest.pop(param)
            rest.pop("page", None)
            query = rest.urlencode()
            found.append({"name": text, "remove_url": f"{base}?{query}" if query else base})
        return found

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)
        shapes, colours = shape_values(), list(MetalColour.objects.filter(is_active=True))
        stone_groups = [(GROUPS[p], values) for p in STONE_PARAMS if (values := list(GROUPS[p].values()))]
        ctx.update(
            category=self.category,
            categories=Category.objects.filter(is_active=True, parent__isnull=True).annotate(
                n=Count("products", filter=Q(products__is_active=True), distinct=True)
                + Count("children__products", filter=Q(children__products__is_active=True), distinct=True)),
            subcategories=self.category.children.filter(is_active=True) if self.category else [],
            shapes=shapes,
            colours=colours,
            stone_groups=[{"param": g.param, "title": g.title, "values": values, "current": self.filters.get(g.param, "")}
                          for g, values in stone_groups],
            filters=self.filters,
            active_filters=self.active_filters(shapes, stone_groups, colours),
            querystring=params.urlencode(),
        )
        return ctx


class ProductDetailView(DetailView):
    template_name = "products/detail.html"
    context_object_name = "product"

    def get_queryset(self):
        qs = Product.objects.select_related("category", "diamond_shape", "default_colour").prefetch_related(
            "metal_colours", "ring_sizes", "images__metal_colour")
        if not can_use_admin(self.request.user):
            qs = qs.active()
        return qs

    def get_context_data(self, **kwargs):
        from urllib.parse import quote

        from apps.website.models import SiteSettings

        from .media import (
            _unique, colour_key, colour_options, colour_slug, product_colours, product_media, starting_colour,
        )

        ctx = super().get_context_data(**kwargs)
        product = self.object
        if not product.in_stock:  # perhaps an order that was never paid still holds it
            from apps.payments.services import release_unpaid

            release_unpaid()
            product.refresh_from_db(fields=["stock_quantity"])
        site = SiteSettings.load()
        colours = product_colours(product)
        variations = None
        if product.is_variable:
            variations = list(product.variations.filter(is_active=True).prefetch_related(
                "attribute_values__attribute", "gallery_images"))
        media = product_media(product, variations)
        # A card on the homepage passes on the colour chosen there: ?colour=18k-rose-gold. Unknown colours are ignored.
        asked = colour_slug(self.request.GET.get("colour", "")[:80])
        selected = product.default_colour if product.default_colour in colours else (colours[0] if colours else None)
        selected = next((c for c in colours if asked and colour_slug(c.name) == asked), selected)
        initial = media["colours"].get(colour_key(selected.name)) if selected else None
        initial = initial or media["untagged"]  # the parent's own photos (incl. the main image), never another colour's
        if not colours:  # no colour to choose: show every photo, main image first
            initial = _unique(media["shared"] + media["default"])

        paras = [x.strip() for x in product.description.replace("\r\n", "\n").split("\n\n") if x.strip()]
        reviews = product.reviews.approved().select_related("user", "product").order_by("-review_date", "-created_at")
        stats = reviews.aggregate(avg=Avg("rating"), n=Count("id"))
        user = self.request.user
        preselected = set()
        if product.is_variable:
            ctx.update(self.variation_context(product, variations))
            # Start with the default metal colour chosen (WooCommerce "default form values"), so the photos shown
            # on arrival match a selected swatch instead of jumping when the customer picks one.
            for group in ctx["variation_attributes"]:
                # Metal colour: shown as swatches, or (dropdown / buttons) its values have gallery photos.
                group["is_colour"] = group["attribute"].display == "swatches" or any(
                    colour_key(v.value) in media["colours"] for v in group["values"])
                if group["is_colour"]:
                    wanted = colour_key(selected.name) if selected else None
                    value = next((v for v in group["values"] if colour_key(v.value) == wanted), group["values"][0])
                    value = next((v for v in group["values"] if asked and colour_slug(v.value) == asked), value)
                    preselected.add(value.pk)
                    initial = media["colours"].get(colour_key(value.value)) or media["untagged"]
            # Every option already chosen (colour is the only one): the photos of that exact variation.
            chosen = next((v["id"] for v in ctx["variation_data"] if set(v["values"]) == preselected), None)
            initial = media["variations"].get(chosen) or initial

        # Attributes ticked for the product but not used for variations: shown as product information (WooCommerce)
        used = set(product.variation_attributes.values_list("pk", flat=True))
        used |= set(product.hidden_attributes.values_list("pk", flat=True))  # “Visible on the product page” off
        info, shapes = {}, []
        for value in product.variation_values.select_related("attribute").order_by("attribute__sort_order", "sort_order"):
            if value.attribute_id not in used and value.attribute.is_active:
                if value.attribute.is_diamond_shape and value.is_active:
                    shapes.append(value)  # shown as “View with Diamond Shape” pictures, not as a text row
                    continue
                info.setdefault(value.attribute.name, []).append(value.value)
        if not shapes and product.diamond_shape_id and not product.is_variable:
            shapes = [product.diamond_shape]  # a shape not copied to the attribute yet

        stones = list(product.stone_options.filter(is_active=True))
        phone_digits = "".join(ch for ch in site.whatsapp_number if ch.isdigit())
        message = (site.whatsapp_message or "").replace("{product}", product.name)
        related = list(Product.objects.active().filter(category=product.category).exclude(pk=product.pk)
                       .prefetch_related("images__metal_colour", "metal_colours",
                                         "variations__attribute_values__attribute", "variations__gallery_images")
                       .select_related("default_colour")[:4])
        related_cards = []
        for p in related:
            p_media = product_media(p)
            options = colour_options(p, p_media)
            photos = p_media["default"]
            colour = starting_colour(p, options, photos[0]["src"] if photos else "")
            related_cards.append({"product": p, "colours": options, "selected": colour["slug"] if colour else "",
                                  "photos": (colour["photos"] if colour else []) or photos})
        ctx.update(
            site=site,
            colours=colours,
            selected_colour=selected,
            media=media,
            initial_gallery=initial,
            preselected=preselected,
            product_shapes=shapes,
            # variable products: the colours their variations come in; simple products: the ticked metal colours
            colour_names=", ".join(
                v.value for g in ctx.get("variation_attributes", []) if g["is_colour"]
                for v in g["values"]) if product.is_variable else ", ".join(c.name for c in colours),
            info_attributes=[(name, ", ".join(values)) for name, values in info.items()],
            description_lead=(paras[0] if paras else product.short_description),
            description_rest="\n\n".join(paras[1:]),
            details=product.details or product.description,
            shipping_info=product.shipping_info or site.shipping_info,
            returns_info=product.returns_info or site.returns_info,
            stones=stones,
            whatsapp_url=f"https://wa.me/{phone_digits}?text={quote(message)}" if phone_digits else "",
            phone_link="".join(ch for ch in site.phone if ch.isdigit() or ch == "+"),
            cart_form=AddToCartForm(product=product, initial={"colour": selected.pk if selected else None}),
            reviews=reviews,
            review_avg=stats["avg"],
            review_count=stats["n"],
            review_form=ReviewForm(user=user),
            has_reviewed=user.is_authenticated and product.reviews.filter(user=user).exists(),
            in_wishlist=user.is_authenticated and user.wishlist.filter(product=product).exists(),
            related=related_cards,
            card_media={str(c["product"].pk): {o["slug"]: o["photos"] for o in c["colours"]} for c in related_cards},
        )
        return ctx

    @staticmethod
    def variation_context(product, variations):
        """Data for the option pickers: only attributes/values used by ACTIVE variations are offered."""
        used = {v.pk for var in variations for v in var.attribute_values.all()}
        attributes = []
        for attribute in product.variation_attributes.filter(is_active=True).prefetch_related("values"):
            values = [v for v in attribute.values.all() if v.pk in used and v.is_active]
            if values:
                attributes.append({"attribute": attribute, "values": values})
        data = []
        for var in variations:
            data.append({
                "id": var.pk, "sku": var.sku, "values": sorted(v.pk for v in var.attribute_values.all()),
                "on_sale": var.is_on_sale,
                "amount": float(var.current_price), "regular_amount": float(var.regular_price),
                "purchasable": var.is_purchasable, "availability": var.availability_label,
                "stock": var.stock_quantity if var.availability == var.Availability.STOCK else None,
                "description": var.description,
                "label": var.display_name,
            })
        return {"variation_attributes": attributes, "variation_data": data,
                "price_from": min((v.current_price for v in variations if v.is_purchasable), default=None)}


REVIEW_LIMIT_PER_HOUR = 3


def client_fingerprint(request):
    """A one-way hash of the visitor's IP address (the IP itself is never stored)."""
    return hashlib.sha256(f"{settings.SECRET_KEY}:{client_ip(request)}".encode()).hexdigest()


@require_POST
def add_review(request, slug):
    """Public "Send review": signed-in customers AND guests. Saved as PENDING for staff to approve or reject."""
    product = get_object_or_404(Product.objects.active(), slug=slug)
    back = redirect(product.get_absolute_url() + "#reviews")
    user = request.user if request.user.is_authenticated else None
    if user and Review.objects.filter(product=product, user=user).exists():
        messages.info(request, "You have already reviewed this product. Thank you!")
        return back
    fingerprint = client_fingerprint(request)
    recent = Review.objects.filter(ip_hash=fingerprint, created_at__gte=timezone.now() - timedelta(hours=1)).count()
    if recent >= REVIEW_LIMIT_PER_HOUR:
        messages.error(request, "You have sent several reviews in a short time. Please try again later.")
        return back
    form = ReviewForm(request.POST, request.FILES, user=user)
    if not form.is_valid():
        errors = "; ".join(f"{form.fields[f].label if f in form.fields else ''} {e[0]}".strip() for f, e in form.errors.items())
        messages.error(request, f"Your review was not sent: {errors}")
        return back
    review = form.save(commit=False)
    if user is None and Review.objects.filter(product=product, email__iexact=review.email).exists():
        messages.info(request, "A review from this email address has already been received for this piece. Thank you!")
        return back
    if Review.objects.filter(product=product, body__iexact=review.body).exists():
        messages.info(request, "This review has already been received. Thank you!")
        return back
    review.product, review.user, review.ip_hash = product, user, fingerprint
    review.status, review.source = Review.Status.PENDING, Review.Source.CUSTOMER  # never approved by the customer
    if user:
        review.email = user.email
        review.name = review.name or user.get_full_name() or user.first_name
    review.save()
    messages.success(request, "Thank you! Your review has been received and will appear once our team has approved it.")
    return back
