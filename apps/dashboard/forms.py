from django import forms
from django.db import models
from django.forms import inlineformset_factory

from django.contrib.auth import get_user_model
from django.forms import BaseInlineFormSet

from apps.appointments.models import Appointment
from apps.appointments.services import save_and_notify
from apps.megamenu.links import validate_menu_url
from apps.orders.models import Order, Payment
from apps.website.models import (
    CustomStyle, HomePage, HomeSection, HomeSectionImage, Page, PageBlock, SiteSettings, SystemPage,
)
from apps.products.models import (
    Attribute,
    AttributeValue,
    Category,
    DiamondShape,
    MetalColour,
    Product,
    ProductImage,
    ProductVariation,
    Review,
    RingSize,
    VariationImage,
    validate_image_size,
)

from .models import DashboardTheme

User = get_user_model()


class MultipleFileInput(forms.ClearableFileInput):
    """A file input that lets you pick several files at once."""

    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    """Validates every selected file as an image and returns a list of files."""

    max_files = 10

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": "image/*"}))
        kwargs.setdefault("required", False)
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        files = data if isinstance(data, (list, tuple)) else ([data] if data else [])
        if len(files) > self.max_files:
            raise forms.ValidationError(f"Please upload at most {self.max_files} photos at a time, then save and add more.")
        cleaned = []
        for f in files:
            f = super().clean(f, initial)
            validate_image_size(f)
            cleaned.append(f)
        if self.required and not cleaned:
            raise forms.ValidationError(self.error_messages["required"], code="required")
        return cleaned


class StyledFormMixin:
    """Gives every widget the dashboard CSS class and the right HTML input type
    (date pickers, colour pickers, textareas), so templates stay simple."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(field, forms.DateTimeField):
                field.widget = widget = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")
            elif isinstance(field, forms.DateField):
                field.widget = widget = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
            elif name.startswith("colour_"):
                widget.input_type = "color"  # attrs["type"] would be ignored (Django renders widget.input_type first)
                widget.attrs.update({"class": "input input-colour"})
                continue
            elif name in ("hex_code", "colour", "background_colour", "text_colour"):
                # Optional colours: a text box (may stay empty) with a colour-picker helper next to it.
                widget.attrs.update({"placeholder": "#RRGGBB (optional)", "data-colour-text": "1", "maxlength": 7})
            elif isinstance(widget, forms.Textarea):
                widget.attrs.setdefault("rows", 4)
            elif isinstance(widget, forms.ClearableFileInput) and not getattr(widget, "allow_multiple_selected", False):
                widget.template_name = "dashboard/widgets/clearable_file.html"
            if isinstance(widget, (forms.CheckboxInput, forms.CheckboxSelectMultiple, forms.RadioSelect)):
                continue
            css = widget.attrs.get("class", "")
            widget.attrs["class"] = f"{css} input".strip()


def validate_optional_hex(value):
    import re

    value = (value or "").strip()
    if value and not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
        raise forms.ValidationError("Use a colour code like #1D2B4A, or leave it empty.")
    return value


class DashboardModelForm(StyledFormMixin, forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "slug" in self.fields:
            self.fields["slug"].required = False
            self.fields["slug"].help_text = "Web address part. Leave empty to create it automatically."


class ProductForm(DashboardModelForm):
    gallery_upload = MultipleImageField(
        label="Upload gallery images",
        help_text="Choose up to 10 photos per save (max 15 MB each). You can choose more than once — "
                  "each choice is added to the list.",
    )
    gallery_colour = forms.ModelChoiceField(
        queryset=MetalColour.objects.filter(is_active=True),
        required=False,
        label="These new images show the colour",
        empty_label="All colours (shared images)",
    )
    tags_text = forms.CharField(
        label="Tags", required=False, max_length=500,
        help_text="Separate with commas, e.g. lab-grown, bestseller, three stone.")

    class Meta:
        model = Product
        fields = [
            "name", "slug", "sku", "product_type", "variation_values", "category", "brand", "short_description",
            "description", "details", "shipping_info", "returns_info",
            "regular_price", "sale_price", "sale_start", "sale_end", "price_prefix",
            "main_image", "metal_type", "material", "metal_colours", "default_colour",
            "ring_sizes", "stone_options", "delivery_time", "weight", "dimensions",
            "stock_quantity", "made_to_order", "is_active", "is_featured", "is_new_arrival", "is_best_seller",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 6}),
            "short_description": forms.Textarea(attrs={"rows": 2}),
            "details": forms.Textarea(attrs={"rows": 4}),
            "shipping_info": forms.Textarea(attrs={"rows": 3}),
            "returns_info": forms.Textarea(attrs={"rows": 3}),
            "metal_colours": forms.CheckboxSelectMultiple,
            "ring_sizes": forms.CheckboxSelectMultiple,
            "stone_options": forms.CheckboxSelectMultiple,
            "variation_values": forms.CheckboxSelectMultiple,
            "sale_start": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "sale_end": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }
        help_texts = {"slug": "Web address part. Leave empty to create it from the name."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["slug"].required = False
        self.fields["sku"].required = False
        self.fields["sku"].help_text = "Stock-keeping unit. Leave empty to make one from the product name."
        self.fields["category"].queryset = Category.objects.filter(is_active=True) | Category.objects.filter(
            pk=getattr(self.instance, "category_id", None)
        )
        self.fields["metal_colours"].queryset = MetalColour.objects.filter(is_active=True)
        self.fields["default_colour"].queryset = MetalColour.objects.filter(is_active=True)
        self.fields["ring_sizes"].queryset = RingSize.objects.filter(is_active=True)
        self.fields["variation_values"].queryset = AttributeValue.objects.filter(attribute__is_active=True).select_related("attribute")
        self.fields["variation_values"].label = "Attribute values this product comes in"
        from apps.products.models import StoneOption
        self.fields["stone_options"].queryset = StoneOption.objects.filter(is_active=True) | StoneOption.objects.filter(
            pk__in=self.instance.stone_options.values("pk") if self.instance.pk else [])
        self.fields["stone_options"].label = "Stones offered with “Choose your stone”"
        if self.instance.pk:
            self.fields["tags_text"].initial = ", ".join(self.instance.tags.values_list("name", flat=True))
        self.fields["product_type"].help_text = (
            "Simple product: one price; customers still choose the metal colour and ring size you tick below. "
            "Variable product (like WooCommerce): price or stock differs per option — tick the values under "
            "Attributes, then Variations › Generate variations.")
        self.fields["regular_price"].required = False
        self.fields["regular_price"].help_text = ("Required for simple products. Variable products show the lowest "
                                                  "variation price automatically.")

    def save_tags(self, product):
        from apps.products.models import Tag
        names = {n.strip()[:60] for n in self.cleaned_data.get("tags_text", "").split(",") if n.strip()}
        tags = []
        for name in sorted(names):
            tag = Tag.objects.filter(name__iexact=name).first() or Tag.objects.create(name=name)
            tags.append(tag)
        product.tags.set(tags)

    def clean_sku(self):
        sku = (self.cleaned_data.get("sku") or "").strip().upper()
        if not sku:  # WooCommerce: SKU is optional — make a unique one from the name
            from django.utils.text import slugify
            base = (slugify(self.cleaned_data.get("name", "")).upper() or "PRODUCT")[:52]
            sku, n = base, 2
            others = Product.objects.exclude(pk=self.instance.pk)
            while others.filter(sku__iexact=sku).exists() or ProductVariation.objects.filter(sku__iexact=sku).exists():
                sku, n = f"{base}-{n}", n + 1
            return sku
        if ProductVariation.objects.filter(sku__iexact=sku).exists():
            raise forms.ValidationError("A product variation already uses this SKU.")
        return sku

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("product_type") == Product.ProductType.VARIABLE:
            typed = any(v.strip() for k, v in self.data.items() if k.startswith("new_values_")) or \
                (self.data.get("custom_attr_name", "").strip() and self.data.get("custom_attr_values", "").strip())
            if not cleaned.get("variation_values") and not typed:
                self.add_error("variation_values", (
                    "Under Attributes, tick the values this ring comes in (e.g. 18K Yellow Gold, 18K Rose Gold), "
                    "then click “Generate variations”. Tip: if the price is the same in every colour and size, choose "
                    "“Simple product” instead — customers still choose the metal colour and ring size you tick below."))
            if cleaned.get("regular_price") is None:
                cleaned["regular_price"] = self.instance.regular_price if self.instance.pk else 0
                self.instance.regular_price = cleaned["regular_price"]
        elif cleaned.get("regular_price") is None:
            self.add_error("regular_price", "Enter the price.")
        default = cleaned.get("default_colour")
        colours = cleaned.get("metal_colours")
        if default and colours is not None and default not in colours:
            self.add_error("default_colour", "The default colour must be one of the ticked metal colours.")
        return cleaned


class BaseProductImageFormSet(forms.BaseInlineFormSet):
    def add_fields(self, form, index):
        super().add_fields(form, index)
        form.fields["metal_colour"].empty_label = "All colours"

    def clean(self):
        super().clean()
        featured = [f for f in self.forms if f.cleaned_data.get("is_featured") and not f.cleaned_data.get("DELETE")]
        if len(featured) > 1:
            raise forms.ValidationError("Choose only one featured image.")


ProductImageFormSet = inlineformset_factory(
    Product,
    ProductImage,
    fields=["image", "metal_colour", "alt_text", "is_featured", "sort_order"],
    widgets={"image": forms.FileInput(attrs={"accept": "image/*"})},  # choosing a file replaces the photo
    formset=BaseProductImageFormSet,
    extra=0,
    can_delete=True,
)


def unique_variation_sku(product_sku, values, taken=(), exclude_pk=None):
    """e.g. 3-STONE47-18K-ROSE-GOLD-G: product SKU + option names, made unique."""
    base = "-".join([product_sku or "VAR"] + [v.slug or v.value for v in values]).upper()
    base = "".join(ch if ch.isalnum() or ch == "-" else "-" for ch in base)[:55].strip("-")
    sku, i = base, 2
    while (sku in taken or ProductVariation.objects.filter(sku__iexact=sku).exclude(pk=exclude_pk).exists()
           or Product.objects.filter(sku__iexact=sku).exists()):
        sku, i = f"{base[:52]}-{i}", i + 1
    return sku


class VariationRowForm(StyledFormMixin, forms.ModelForm):
    """One variation row on the product page (WooCommerce style): one choice per attribute, then SKU, prices,
    stock, image and description. The SKU is filled in automatically when left empty."""

    class Meta:
        model = ProductVariation
        fields = ["name", "sku", "regular_price", "sale_price", "sale_start", "sale_end", "stock_quantity",
                  "availability", "image", "weight", "dimensions", "description", "is_active", "sort_order"]
        widgets = {"description": forms.Textarea(attrs={"rows": 2}),
                   "image": forms.FileInput(attrs={"accept": "image/*"}),  # choosing a file replaces it
                   "sort_order": forms.HiddenInput,
                   "sale_start": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
                   "sale_end": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")}
        labels = {"is_active": "Enabled", "availability": "Stock status"}

    gallery_upload = MultipleImageField(label="Add gallery photos", help_text="This variation's own gallery "
                                        "(e.g. all Rose Gold photos). Up to 10 per save.")

    def __init__(self, *args, attributes=(), used_attribute_ids=(), product_sku="", **kwargs):
        super().__init__(*args, **kwargs)
        self.attributes = list(attributes)
        self.used_attribute_ids = set(used_attribute_ids)
        self.product_sku = product_sku
        self.fields["sku"].required = False
        self.fields["sku"].help_text = "Leave empty to create it automatically."
        if not self.instance.pk:  # like WooCommerce's default "In stock": new variations can be bought right away
            self.initial.setdefault("availability", ProductVariation.Availability.MADE_TO_ORDER)
        self.fields["regular_price"].required = False
        self.fields["stock_quantity"].required = False
        self.fields["sort_order"].required = False
        current = {}
        if self.instance.pk:
            current = {v.attribute_id: v.pk for v in self.instance.attribute_values.all()}
        for attribute in self.attributes:
            name = f"attr_{attribute.pk}"
            self.fields[name] = forms.TypedChoiceField(
                label=attribute.name, required=False, coerce=int, empty_value=None,
                choices=[("", f"Choose {attribute.name.lower()}…")] + [(v.pk, v.value) for v in attribute.values.all()])
            self.fields[name].widget.attrs.update({"class": "input var-attr", "data-attribute": attribute.pk})
            self.fields[name].attribute_id = attribute.pk
            if attribute.pk in current:
                self.initial.setdefault(name, current[attribute.pk])

    def attribute_fields(self):
        return [self[f"attr_{a.pk}"] for a in self.attributes]

    def chosen_values(self):
        values = []
        for attribute in self.attributes:
            if attribute.pk not in self.used_attribute_ids:
                continue
            pk = self.cleaned_data.get(f"attr_{attribute.pk}")
            if pk:
                values.append(next(v for v in attribute.values.all() if v.pk == pk))
        return values

    def clean(self):
        cleaned = super().clean()
        if self.cleaned_data.get("DELETE"):
            return cleaned
        for attribute in self.attributes:
            if attribute.pk in self.used_attribute_ids and not cleaned.get(f"attr_{attribute.pk}"):
                self.add_error(f"attr_{attribute.pk}", f"Choose the {attribute.name.lower()}.")
        if cleaned.get("regular_price") is None:
            self.add_error("regular_price", "Enter a price (tip: Bulk actions › Set regular prices fills every row).")
        if cleaned.get("stock_quantity") is None:
            cleaned["stock_quantity"] = 0
        sale, regular = cleaned.get("sale_price"), cleaned.get("regular_price")
        if sale is not None and regular is not None and sale >= regular:
            self.add_error("sale_price", "Sale price must be lower than the regular price.")
        sku = (cleaned.get("sku") or "").strip().upper()
        if sku and (ProductVariation.objects.filter(sku__iexact=sku).exclude(pk=self.instance.pk).exists()
                    or Product.objects.filter(sku__iexact=sku).exists()):
            self.add_error("sku", "This SKU is already used.")
        cleaned["sku"] = sku
        return cleaned

    def save(self, commit=True):
        variation = super().save(commit=commit)
        if commit:
            variation.attribute_values.set(self.chosen_values())
            start = (variation.gallery_images.aggregate(m=models.Max("sort_order"))["m"] or 0) + 1
            for i, upload in enumerate(self.cleaned_data.get("gallery_upload") or []):
                VariationImage.objects.create(variation=variation, image=upload, sort_order=start + i,
                                              alt_text=variation.display_name[:200])
        return variation


class BaseVariationFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        seen, used_skus = {}, set()
        for n, form in enumerate(self.forms, 1):
            if not form.has_changed() and not form.instance.pk or form.cleaned_data.get("DELETE"):
                continue
            combo = tuple(sorted(v.pk for v in form.chosen_values()))
            if combo in seen:
                raise forms.ValidationError(
                    f"Variations {seen[combo]} and {n} have the same options. Each combination can only be used once.")
            seen[combo] = n
            sku = form.cleaned_data.get("sku")
            if not sku:
                sku = unique_variation_sku(self.product_sku, form.chosen_values(), taken=used_skus,
                                           exclude_pk=form.instance.pk)
                form.cleaned_data["sku"] = sku
                form.instance.sku = sku
            if sku in used_skus:
                raise forms.ValidationError(f"Two variations use the SKU {sku}. Each SKU must be different.")
            used_skus.add(sku)

    @property
    def product_sku(self):
        return self.form_kwargs.get("product_sku", "")


VariationFormSet = inlineformset_factory(
    Product, ProductVariation, form=VariationRowForm, formset=BaseVariationFormSet, extra=0, can_delete=True,
)


class CategoryForm(DashboardModelForm):
    class Meta:
        model = Category
        fields = ["name", "slug", "parent", "description", "image", "sort_order", "is_active", "show_in_menu"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["slug"].required = False
        if self.instance.pk:
            self.fields["parent"].queryset = Category.objects.exclude(pk=self.instance.pk)


def resource_form_for(resource):
    if resource.form_class:
        return resource.form_class
    return forms.modelform_factory(resource.model, form=DashboardModelForm, fields=resource.fields)


class AppointmentAdminForm(DashboardModelForm):
    """Emails the customer when the status changes to Confirmed (see apps/appointments/services.py)."""

    class Meta:
        model = Appointment
        fields = ["name", "email", "phone", "kind", "date", "time", "interest", "message", "status", "staff_note"]

    def save(self, commit=True):
        if not commit:
            return super().save(commit=False)
        return save_and_notify(self.instance, super().save)


class OrderStatusForm(DashboardModelForm):
    notify_customer = forms.BooleanField(required=False, initial=True, label="Email the customer about this change")

    class Meta:
        model = Order
        fields = ["status", "staff_note"]
        widgets = {"staff_note": forms.Textarea(attrs={"rows": 3})}


class PaymentRecordForm(DashboardModelForm):
    class Meta:
        model = Payment
        fields = ["status", "amount", "transaction_reference", "note"]


class SiteSettingsForm(DashboardModelForm):
    class Meta:
        model = SiteSettings
        fields = "__all__"


class HomePageForm(DashboardModelForm):
    class Meta:
        model = HomePage
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        for name, value in cleaned.items():
            if name.endswith("_url"):
                try:
                    check_safe_url(value)
                except forms.ValidationError as error:
                    self.add_error(name, error)
        return cleaned


# ---------------------------------------------------------------------------
# Attributes & variations
# ---------------------------------------------------------------------------
class AttributeForm(DashboardModelForm):
    class Meta:
        model = Attribute
        fields = ["name", "slug", "display", "sort_order", "is_active", "is_diamond_shape"]


class AttributeValueRowForm(forms.ModelForm):
    def has_changed(self):
        """A new row with no name, colour or picture is an unused blank row, even if its order/active boxes changed."""
        if self.instance.pk is None:
            filled = [self.data.get(self.add_prefix(f), "").strip() for f in ("value", "colour")]
            if not any(filled) and not self.files.get(self.add_prefix("image")):
                return False
        return super().has_changed()


class BaseValueFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        seen = set()
        for form in self.forms:
            if not form.cleaned_data or form.cleaned_data.get("DELETE"):
                continue
            try:
                validate_optional_hex(form.cleaned_data.get("colour"))
            except forms.ValidationError:
                form.add_error("colour", "Use a colour code like #D4AF37, or leave it empty.")
            name = (form.cleaned_data.get("value") or "").strip()
            if not name:  # an option row without a name already shows "This field is required."
                continue
            value = name.lower()
            if value in seen:
                raise forms.ValidationError(f"“{name}” is listed twice.")
            seen.add(value)


AttributeValueFormSet = inlineformset_factory(
    Attribute, AttributeValue, form=AttributeValueRowForm, formset=BaseValueFormSet,
    fields=["value", "colour", "image", "sort_order", "is_active"], extra=3, can_delete=True,
    widgets={"colour": forms.TextInput(attrs={"placeholder": "#RRGGBB", "data-colour-text": "1", "maxlength": 7, "class": "input"}),
             "value": forms.TextInput(attrs={"class": "input"}), "sort_order": forms.NumberInput(attrs={"class": "input"})},
)


class VariationForm(DashboardModelForm):
    """One variation of a variable product. A dropdown is shown for each attribute the product uses."""

    class Meta:
        model = ProductVariation
        fields = ["sku", "regular_price", "sale_price", "stock_quantity", "availability", "image", "description",
                  "sort_order", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, product, **kwargs):
        super().__init__(*args, **kwargs)
        self.product = product
        self.attribute_fields = []
        current = {v.attribute_id: v.pk for v in self.instance.attribute_values.all()} if self.instance.pk else {}
        for attribute in product.variation_attributes.all():
            name = f"attr_{attribute.pk}"
            self.fields[name] = forms.ModelChoiceField(
                queryset=attribute.values.filter(is_active=True) | attribute.values.filter(pk=current.get(attribute.pk, 0)),
                label=attribute.name, initial=current.get(attribute.pk), empty_label=f"Choose {attribute.name.lower()}",
                widget=forms.Select(attrs={"class": "input"}))
            self.attribute_fields.append(name)
        # show the attribute choices first
        order = self.attribute_fields + [f for f in self.fields if f not in self.attribute_fields]
        self.order_fields(order)

    def clean_sku(self):
        sku = self.cleaned_data["sku"].strip().upper()
        if Product.objects.filter(sku__iexact=sku).exists():
            raise forms.ValidationError("A product already uses this SKU.")
        if ProductVariation.objects.filter(sku__iexact=sku).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another variation already uses this SKU.")
        return sku

    def clean(self):
        cleaned = super().clean()
        values = [cleaned.get(name) for name in self.attribute_fields]
        if not self.attribute_fields:
            raise forms.ValidationError("This product has no attributes yet. Tick its attributes on the product form first.")
        if all(values):
            chosen = {v.pk for v in values}
            others = self.product.variations.exclude(pk=self.instance.pk).prefetch_related("attribute_values")
            for other in others:
                if {v.pk for v in other.attribute_values.all()} == chosen:
                    raise forms.ValidationError(f"This combination already exists (SKU {other.sku}). Edit that variation instead.")
        self.chosen_values = [v for v in values if v]
        return cleaned

    def save(self, commit=True):
        variation = super().save(commit=False)
        variation.product = self.product
        variation.save()
        variation.attribute_values.set(self.chosen_values)
        self.product.sync_from_variations()
        return variation


# ---------------------------------------------------------------------------
# Reviews (admin-entered)
# ---------------------------------------------------------------------------
class AdminReviewForm(DashboardModelForm):
    class Meta:
        model = Review
        fields = ["name", "email", "product", "rating", "title", "body", "photo", "review_date", "status"]
        help_texts = {"name": "As the customer wants it shown, e.g. “Sarah A.”",
                      "body": "Type the customer's own words exactly. Do not invent or rewrite reviews."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].required = True
        self.fields["product"].queryset = Product.objects.order_by("name")


class ReviewStatusForm(DashboardModelForm):
    """Customer-submitted reviews: staff may only change the status (never the customer's words)."""

    class Meta:
        model = Review
        fields = ["status"]


# ---------------------------------------------------------------------------
# Customers & passwords
# ---------------------------------------------------------------------------
class CustomerForm(DashboardModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "is_active"]
        labels = {"is_active": "Can sign in (untick to block the account)"}

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if not email:
            raise forms.ValidationError("Enter an email address.")
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this email.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        if user.username and "@" in user.username:
            user.username = user.email  # customers sign in with their email
        if commit:
            user.save()
        return user


class OrderNoteForm(forms.Form):
    text = forms.CharField(label="Add an internal note", widget=forms.Textarea(attrs={"rows": 3, "class": "input"}))


class RefundForm(StyledFormMixin, forms.Form):
    amount = forms.DecimalField(max_digits=12, decimal_places=2, min_value=0.01)
    reason = forms.CharField(max_length=200)
    restock = forms.BooleanField(required=False, initial=True, label="Put the items back into stock")
    confirm = forms.BooleanField(label="I confirm this refund has been / will be paid back to the customer")


# ---------------------------------------------------------------------------
# Website editing
# ---------------------------------------------------------------------------
PRODUCT_CARD_FIELDS = ["show_title", "show_price", "show_wishlist", "show_swatches", "show_thumbs", "show_extra_images",
                       "show_badge", "hover_effect"]
PRODUCT_SECTION_FIELDS = ["source", "category", "product_limit", "layout", "columns_desktop", "columns_tablet",
                          "columns_mobile", *PRODUCT_CARD_FIELDS]


def check_safe_url(value):
    """Buttons and links: this website, https://, e-mail or phone. Never javascript: and the like."""
    if value:
        validate_menu_url(value)
    return value


class HomeSectionForm(DashboardModelForm):
    """One homepage section. The two original product rows keep their texts, category and number of cards in HomePage
    (as before); this form reads and saves them there, so every setting is stored in one place only."""

    TEXT_FIELDS = ["eyebrow", "heading", "text", "image", "button_text", "button_url"]
    ROW_FIELDS = {"eyebrow": "eyebrow", "heading": "title", "text": "text", "button_text": "button_text",
                  "button_url": "button_url", "product_limit": "limit", "category": "category"}

    class Meta:
        model = HomeSection
        fields = ["kind", "admin_title", "is_visible", "sort_order", "anchor",
                  "eyebrow", "heading", "text", "image", "button_text", "button_url",
                  *PRODUCT_SECTION_FIELDS, "background_colour", "background_image", "text_colour", "spacing"]
        widgets = {"text": forms.Textarea(attrs={"rows": 4})}
        labels = {"eyebrow": "Small subtitle", "text": "Description"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        section, drop = self.instance, []
        self.row = HomeSection.PRODUCT_ROWS.get(section.kind) if section.pk else None
        self.home = HomePage.load() if self.row else None
        if section.pk and section.is_builtin:
            self.fields["kind"].disabled = True
        elif section.kind == HomeSection.Kind.PRODUCTS:
            self.fields["kind"].widget = forms.HiddenInput()
        else:
            self.fields["kind"].choices = [(k, v) for k, v in HomeSection.Kind.choices
                                           if k.startswith("custom_") and k != HomeSection.Kind.PRODUCTS]
            self.fields["kind"].label = "Section type"
        if not section.shows_products:
            drop += PRODUCT_SECTION_FIELDS
            if section.pk and section.is_builtin:
                drop += self.TEXT_FIELDS
        else:
            drop += ["image"]
            if self.row:
                drop += ["source", "layout"]
                for name, stored in self.ROW_FIELDS.items():
                    field = HomePage._meta.get_field(f"{self.row}_{stored}")
                    self.initial[name] = field.value_from_object(self.home)
                    if name in ("eyebrow", "heading", "button_text"):
                        self.fields[name].widget.attrs["maxlength"] = field.max_length
                self.fields["heading"].required = True
                self.fields["category"].help_text = ("Used only while no products are chosen below: products of this "
                                                     "category instead of the ticked ones.")
            original = "Original layout" if self.row else None
            for name, usual in (("columns_desktop", 4), ("columns_tablet", 3), ("columns_mobile", 2)):
                choices = [c for c in self.fields[name].choices if c[0] != ""]
                self.fields[name].choices = [("", original or f"Automatic ({usual})")] + choices
        for name in drop:
            del self.fields[name]
        self.fields["background_colour"].required = False

    def clean_background_colour(self):
        return validate_optional_hex(self.cleaned_data.get("background_colour"))

    def clean_text_colour(self):
        return validate_optional_hex(self.cleaned_data.get("text_colour"))

    def clean_button_url(self):
        return check_safe_url((self.cleaned_data.get("button_url") or "").strip())

    def clean_anchor(self):
        anchor = self.cleaned_data.get("anchor")
        if anchor and HomeSection.objects.filter(anchor=anchor).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another section already uses this anchor.")
        return anchor

    def clean(self):
        cleaned = super().clean()
        if self.row:
            for name, stored in self.ROW_FIELDS.items():
                limit = getattr(HomePage._meta.get_field(f"{self.row}_{stored}"), "max_length", None)
                if limit and len(cleaned.get(name) or "") > limit:
                    self.add_error(name, f"Please use at most {limit} characters.")
        if self.instance.shows_products and cleaned.get("button_text") and not cleaned.get("button_url") \
                and "button_url" not in self.errors:
            self.add_error("button_url", "Enter the address the button opens, e.g. /shop/.")
        if cleaned.get("source") == HomeSection.Source.CATEGORY and not cleaned.get("category"):
            self.add_error("category", "Choose the category to show.")
        return cleaned

    def edited_home(self):
        """HomePage with this form's row settings (not saved yet)."""
        for name, stored in self.ROW_FIELDS.items():
            setattr(self.home, f"{self.row}_{stored}", self.cleaned_data[name])
        return self.home

    def save(self, commit=True):
        if self.row:
            home = self.edited_home()
            for name in self.ROW_FIELDS:  # stored in HomePage only
                setattr(self.instance, name, HomeSection._meta.get_field(name).get_default())
            if commit:
                home.save(update_fields=[f"{self.row}_{stored}" for stored in self.ROW_FIELDS.values()])
        return super().save(commit=commit)


class HomeSectionImageForm(forms.ModelForm):
    def clean_link_url(self):
        return check_safe_url((self.cleaned_data.get("link_url") or "").strip())


HomeSectionImageFormSet = inlineformset_factory(
    HomeSection, HomeSectionImage, form=HomeSectionImageForm,
    fields=["image", "alt_text", "caption", "link_url", "sort_order"], extra=3, can_delete=True)


class SystemPageForm(DashboardModelForm):
    class Meta:
        model = SystemPage
        fields = ["eyebrow", "heading", "intro", "image", "button_text", "button_url", "step_labels", "meta_title", "meta_description"]
        widgets = {"intro": forms.Textarea(attrs={"rows": 3}), "step_labels": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.key != SystemPage.Key.PRODUCT:
            del self.fields["step_labels"]


class PageForm(DashboardModelForm):
    class Meta:
        model = Page
        fields = ["title", "slug", "intro", "image", "body", "meta_description", "is_published"]
        widgets = {"body": forms.Textarea(attrs={"rows": 10})}


PageBlockFormSet = inlineformset_factory(
    Page, PageBlock, fields=["kind", "heading", "text", "image", "button_text", "button_url", "sort_order"],
    extra=1, can_delete=True, widgets={"text": forms.Textarea(attrs={"rows": 3})})


class CustomStyleForm(DashboardModelForm):
    class Meta:
        model = CustomStyle
        fields = ["draft_css", "is_active"]
        widgets = {"draft_css": forms.Textarea(attrs={"rows": 22, "spellcheck": "false", "class": "input code"})}
        labels = {"draft_css": "CSS"}

    def clean_draft_css(self):
        css = self.cleaned_data.get("draft_css") or ""
        if len(css) > 100_000:
            raise forms.ValidationError("CSS is too long (max 100,000 characters).")
        if css.count("{") != css.count("}"):
            raise forms.ValidationError("The CSS has unmatched { } brackets. Please check it before saving.")
        if "</style" in css.lower() or "<script" in css.lower():
            raise forms.ValidationError("HTML tags are not allowed in CSS.")
        return css


class DashboardThemeForm(DashboardModelForm):
    class Meta:
        model = DashboardTheme
        fields = list(DashboardTheme.VARIABLES)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, (var, _, _) in DashboardTheme.VARIABLES.items():
            self.fields[name].widget.input_type = "color"
            self.fields[name].widget.attrs.update({"class": "input input-colour", "data-var": var})
