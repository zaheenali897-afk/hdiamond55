"""
Catalogue models.

How the pieces fit together (simple version):
- A Category groups products (Engagement Rings, Wedding Rings ...). Categories can be nested.
- MetalColour, DiamondShape and RingSize are small "lookup" tables you manage in the dashboard,
  so adding a new colour or size never needs a code change.
- A Product links to one Category and one DiamondShape, and to many MetalColours / RingSizes.
- ProductImage holds the gallery. Each image can be tagged with a MetalColour, which is how
  the product page swaps the gallery when a shopper clicks Yellow / Rose / White gold.

Product types
- SIMPLE products work exactly as before: one price, one stock figure, optional colour/size choices.
- VARIABLE products have ProductVariations. You create your own Attributes (e.g. "Metal Colour",
  "Diamond Shape", "Ring Size") with their own AttributeValues, pick which attributes apply to a
  product, then add each variation by hand (its own SKU, price, sale price, stock, image, status).
  Nothing is generated automatically: only the variations you save exist.
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Exists, OuterRef, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify


def unique_slugify(instance, value, slug_field="slug", max_length=200):
    """Create a slug from `value` that is unique for this model (adds -2, -3 ... if needed)."""
    base = slugify(value)[:max_length] or "item"
    slug = base
    model = instance.__class__
    n = 2
    while model.objects.filter(**{slug_field: slug}).exclude(pk=instance.pk).exists():
        suffix = f"-{n}"
        slug = f"{base[: max_length - len(suffix)]}{suffix}"
        n += 1
    return slug


def validate_image_size(file):
    from django.conf import settings

    limit = getattr(settings, "MAX_IMAGE_UPLOAD_SIZE", 15 * 1024 * 1024)
    if getattr(file, "_committed", False):
        return  # an image already saved earlier: only new uploads are checked (a missing file must not stop saving)
    if file and hasattr(file, "size") and file.size > limit:
        raise ValidationError(f"Image is too large. Maximum size is {limit // (1024 * 1024)} MB.")


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class SortableLookup(models.Model):
    """Shared fields for the small lookup tables (colours, shapes, sizes)."""

    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=70, unique=True, blank=True)
    sort_order = models.PositiveIntegerField(default=0, help_text="Lower numbers show first.")
    is_active = models.BooleanField(default=True)

    class Meta:
        abstract = True
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slugify(self, self.name, max_length=70)
        super().save(*args, **kwargs)


def sale_is_running(sale_price, regular_price, start=None, end=None):
    """A sale price applies when it is lower than the regular price and today is inside the sale dates (if any)."""
    if sale_price is None or regular_price is None or sale_price >= regular_price:
        return False
    now = timezone.now()
    return (start is None or start <= now) and (end is None or now <= end)


def check_sale_dates(start, end):
    if start and end and end <= start:
        raise ValidationError({"sale_end": "The sale must end after it starts."})


class Tag(models.Model):
    """Free product tags (e.g. "bestseller", "lab-grown"), used for search and filtering."""

    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=70, unique=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slugify(self, self.name, max_length=70)
        super().save(*args, **kwargs)


class StoneOption(models.Model):
    """A centre stone customers can choose with a ring ("Choose your stone"), managed in the dashboard."""

    name = models.CharField(max_length=120, help_text="e.g. 1.00 ct Lab-grown Round, F/VS1, IGI certified")
    description = models.CharField(max_length=300, blank=True)
    image = models.ImageField(upload_to="stones/", blank=True, validators=[validate_image_size])
    price = models.DecimalField(
        "Price added to the ring", max_digits=10, decimal_places=2, default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))], help_text="0 = included in the ring price.")
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return f"{self.name} (+£{self.price:,.0f})" if self.price else self.name


class Category(TimeStampedModel):
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="children"
    )
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="categories/", blank=True, validators=[validate_image_size])
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    show_in_menu = models.BooleanField(default=False, help_text="Show in the main navigation bar.")

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "categories"
        constraints = [
            models.UniqueConstraint(fields=["parent", "name"], name="unique_category_name_per_parent"),
        ]

    def __str__(self):
        return f"{self.parent} › {self.name}" if self.parent_id else self.name

    def clean(self):
        # Stop a category from being its own parent (or grand-parent).
        node = self.parent
        while node is not None:
            if node.pk == self.pk and self.pk is not None:
                raise ValidationError({"parent": "A category cannot be inside itself."})
            node = node.parent
        # Databases allow duplicate names when parent is empty, so check top-level names here.
        if self.parent_id is None and self.name:
            clash = Category.objects.filter(parent__isnull=True, name__iexact=self.name).exclude(pk=self.pk)
            if clash.exists():
                raise ValidationError({"name": "A top-level category with this name already exists."})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slugify(self, self.name, max_length=140)
        super().save(*args, **kwargs)

    @property
    def product_count(self):
        return self.products.count()


class MetalColour(SortableLookup):
    """E.g. 18K Yellow Gold, 18K Rose Gold, 18K White Gold, Platinum."""

    hex_code = models.CharField(
        max_length=7, blank=True, help_text="Fallback swatch colour, e.g. #D4AF37"
    )
    swatch_image = models.ImageField(
        upload_to="swatches/", blank=True, help_text="Small round swatch shown on product cards."
    )
    image_file = models.CharField(
        "Original image file", max_length=200, blank=True,
        help_text="File name in static/images/ (e.g. round-DOH6jLY6.avif). When that file is there and no picture is "
                  "uploaded, it is added automatically.")


class DiamondShape(SortableLookup):
    """Round, Oval, Pear, Emerald ... Used on product pages and the 'Shape' strip."""

    image = models.ImageField(upload_to="shapes/", blank=True)
    image_file = models.CharField(
        "Original image file", max_length=200, blank=True,
        help_text="File name in static/images/ (e.g. round-DOH6jLY6.avif). When that file is there and no picture is "
                  "uploaded, it is added automatically.")


class RingSize(SortableLookup):
    """UK ring sizes: D, D ½, E ... Z+. Use sort_order to keep them in sequence."""


class ProductQuerySet(models.QuerySet):
    def active(self):
        """Products customers can see: switched on, and (for variable products) with at least one
        active variation — so a variable product is hidden until you have added its variations."""
        has_variation = ProductVariation.objects.filter(product=OuterRef("pk"), is_active=True)
        return self.filter(is_active=True).filter(
            Q(product_type=Product.ProductType.SIMPLE) | Q(Exists(has_variation)))

    def in_stock(self):
        return self.filter(stock_quantity__gt=0)


class Attribute(models.Model):
    """A variation attribute you define yourself, e.g. "Metal Colour", "Diamond Shape", "Ring Size"."""

    class Display(models.TextChoices):
        BUTTONS = "buttons", "Buttons"
        SWATCHES = "swatches", "Colour / image swatches"
        DROPDOWN = "dropdown", "Dropdown list"

    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=70, unique=True, blank=True)
    display = models.CharField("Show as", max_length=20, choices=Display.choices, default=Display.BUTTONS)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    is_diamond_shape = models.BooleanField(
        "Use as Diamond shapes", default=False,
        help_text="Its values (with pictures) are the diamond shapes of the website: the homepage “Shop by shape” "
                  "section, the shop's shape filter and the product pages.")

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slugify(self, self.name, max_length=70)
        super().save(*args, **kwargs)

    @property
    def value_list(self):
        return ", ".join(v.value for v in self.values.all())


class AttributeValue(models.Model):
    """One option of an attribute, e.g. "Yellow Gold" for "Metal Colour"."""

    attribute = models.ForeignKey(Attribute, on_delete=models.CASCADE, related_name="values")
    value = models.CharField(max_length=60)
    slug = models.SlugField(max_length=70, blank=True)
    colour = models.CharField(max_length=7, blank=True, help_text="Optional swatch colour, e.g. #D4AF37")
    image = models.ImageField(upload_to="attributes/", blank=True, validators=[validate_image_size],
                              help_text="Optional small swatch image.")
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["attribute__sort_order", "attribute__name", "sort_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["attribute", "value"], name="unique_value_per_attribute"),
            models.UniqueConstraint(fields=["attribute", "slug"], name="unique_value_slug_per_attribute"),
        ]

    @property
    def name(self):
        """Same name as the old DiamondShape lookup, so shape templates work with attribute values too."""
        return self.value

    def __str__(self):
        return f"{self.attribute.name}: {self.value}"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.value)[:60] or "value"
            slug, n = base, 2
            while AttributeValue.objects.filter(attribute_id=self.attribute_id, slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        super().save(*args, **kwargs)


class Product(TimeStampedModel):
    class ProductType(models.TextChoices):
        SIMPLE = "simple", "Simple product"
        VARIABLE = "variable", "Variable product (with variations)"

    class MetalType(models.TextChoices):
        GOLD_18K = "18k_gold", "18K Gold"
        GOLD_9K = "9k_gold", "9K Gold"
        PLATINUM = "platinum", "Platinum"
        SILVER = "silver", "Sterling Silver"

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    sku = models.CharField("SKU", max_length=60, unique=True)
    product_type = models.CharField(max_length=20, choices=ProductType.choices, default=ProductType.SIMPLE)
    variation_attributes = models.ManyToManyField(
        Attribute, blank=True, related_name="products",
        help_text="Variable products only: the attributes customers choose from (e.g. Metal Colour, Ring Size).")
    variation_values = models.ManyToManyField(
        "AttributeValue", blank=True, related_name="value_products",
        help_text="Variable products only: the attribute values this product comes in (like WooCommerce's "
                  "attribute terms). “Generate variations” makes one variation per combination.")
    hidden_attributes = models.ManyToManyField(
        Attribute, blank=True, related_name="hidden_on_products",
        help_text="Attributes NOT shown in the product information list (WooCommerce “Visible on the product page” off).")
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="products",
        help_text="Categories with products cannot be deleted until products are moved.",
    )
    short_description = models.CharField(max_length=300, blank=True)
    description = models.TextField(blank=True)

    regular_price = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.00"))]
    )
    sale_price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Leave empty if the product is not on sale.",
    )
    price_prefix = models.CharField(
        max_length=20, blank=True, default="from",
        help_text='Shown before the price, e.g. "from". Leave empty to hide.',
    )

    main_image = models.ImageField(upload_to="products/main/", blank=True, validators=[validate_image_size])
    metal_type = models.CharField(max_length=20, choices=MetalType.choices, default=MetalType.GOLD_18K)
    material = models.CharField(max_length=120, blank=True, help_text="e.g. Lab-grown diamond, Natural diamond")
    metal_colours = models.ManyToManyField(MetalColour, blank=True, related_name="products")
    default_colour = models.ForeignKey(
        MetalColour, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="Colour selected when the page first opens.",
    )
    ring_sizes = models.ManyToManyField(RingSize, blank=True, related_name="products")
    diamond_shape = models.ForeignKey(
        DiamondShape, null=True, blank=True, on_delete=models.SET_NULL, related_name="products"
    )
    delivery_time = models.CharField(max_length=60, blank=True, default="3–4 weeks")

    stock_quantity = models.PositiveIntegerField(default=0)
    made_to_order = models.BooleanField(
        "Made to order", default=False,
        help_text="Simple products only: customers can buy it even when stock is 0 (it is made after ordering).")
    is_active = models.BooleanField("Active (visible on website)", default=True)
    is_featured = models.BooleanField("Featured", default=False)
    is_new_arrival = models.BooleanField("New arrival", default=False)
    is_best_seller = models.BooleanField("Best seller", default=False)

    # ---- WooCommerce-style extras ----
    brand = models.CharField(max_length=120, blank=True)
    tags = models.ManyToManyField(Tag, blank=True, related_name="products")
    sale_start = models.DateTimeField("Sale starts", null=True, blank=True,
                                      help_text="Optional: the sale price only applies from this date.")
    sale_end = models.DateTimeField("Sale ends", null=True, blank=True,
                                    help_text="Optional: the sale price stops applying after this date.")
    weight = models.DecimalField("Weight (g)", max_digits=8, decimal_places=2, null=True, blank=True)
    dimensions = models.CharField(max_length=120, blank=True, help_text="e.g. Band width 2 mm, setting height 6 mm")
    details = models.TextField("Product details", blank=True,
                               help_text="Shown in “Product details” on the product page.")
    shipping_info = models.TextField("Shipping & handling", blank=True,
                                     help_text="Leave empty to use the text from Site settings.")
    returns_info = models.TextField("Returns policy", blank=True,
                                    help_text="Leave empty to use the text from Site settings.")
    stone_options = models.ManyToManyField(
        StoneOption, blank=True, related_name="products",
        help_text="Stones offered with “Choose your stone”. None = the button opens an appointment instead.")

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["is_active", "category"]),
            models.Index(fields=["is_active", "is_featured"]),
            models.Index(fields=["regular_price"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(sale_price__isnull=True) | Q(sale_price__lt=models.F("regular_price")),
                name="sale_price_below_regular_price",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.sku})"

    # ---- validation -------------------------------------------------------
    def clean(self):
        if (
            self.sale_price is not None
            and self.regular_price is not None
            and self.sale_price >= self.regular_price
        ):
            raise ValidationError({"sale_price": "Sale price must be lower than the regular price."})
        check_sale_dates(self.sale_start, self.sale_end)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slugify(self, self.name, max_length=220)
        if self.sku:
            self.sku = self.sku.strip().upper()
        super().save(*args, **kwargs)

    # ---- helpers used by templates ---------------------------------------
    def get_absolute_url(self):
        return reverse("products:detail", kwargs={"slug": self.slug})

    @property
    def is_variable(self):
        return self.product_type == self.ProductType.VARIABLE

    @property
    def active_variations(self):
        return self.variations.filter(is_active=True)

    def sync_from_variations(self):
        """Variable products: keep the product's display price ("from £…") and total stock in step with
        its variations, so listings, sorting and filters keep working. Called whenever variations change."""
        if not self.is_variable or not self.pk:
            return
        variations = list(self.variations.filter(is_active=True))
        sellable = [v for v in variations if v.availability != ProductVariation.Availability.UNAVAILABLE] or variations
        fields = {"stock_quantity": sum(v.stock_quantity for v in variations)}
        if sellable:
            cheapest = min(sellable, key=lambda v: v.current_price)
            fields.update(regular_price=cheapest.regular_price,
                          sale_price=cheapest.sale_price if cheapest.is_on_sale else None)
        Product.objects.filter(pk=self.pk).update(**fields)
        for key, value in fields.items():
            setattr(self, key, value)

    @property
    def is_on_sale(self):
        return sale_is_running(self.sale_price, self.regular_price, self.sale_start, self.sale_end)

    @property
    def current_price(self):
        return self.sale_price if self.is_on_sale else self.regular_price

    @property
    def in_stock(self):
        """Can a customer buy it right now?"""
        if self.is_variable:
            return any(v.is_purchasable for v in self.variations.all())  # prefetched on lists
        return self.made_to_order or self.stock_quantity > 0

    def can_supply(self, quantity):
        """Simple products: enough stock for `quantity`, or made to order."""
        return self.made_to_order or self.stock_quantity >= quantity

    @property
    def availability_label(self):
        if not self.is_active:
            return "Hidden"
        if self.is_variable:
            return "Choose options" if self.in_stock else "Made to order"
        if self.stock_quantity == 0:
            return "Made to order" if self.made_to_order else "Out of stock"
        if self.stock_quantity <= 3:
            return "Low stock"
        return "In stock"

    @property
    def admin_price_range(self):
        """(lowest, highest) current price of the enabled variations — the price column of the product table.
        Uses prefetched variations when available."""
        prices = [v.current_price for v in self.variations.all() if v.is_active]
        return (min(prices), max(prices)) if prices else None

    @property
    def stock_status(self):
        """WooCommerce-style stock status for the product table: (key, label)."""
        if self.is_variable:
            active = [v for v in self.variations.all() if v.is_active]
            if any(v.is_purchasable and v.availability == v.Availability.STOCK for v in active):
                return "instock", "In stock"
            if any(v.is_purchasable for v in active):
                return "backorder", "Made to order"
            return "outofstock", "Out of stock"
        if self.stock_quantity > 0:
            return "instock", "In stock"
        return ("backorder", "Made to order") if self.made_to_order else ("outofstock", "Out of stock")

    @property
    def display_image(self):
        """The gallery image marked "Featured", otherwise the main image, otherwise the first gallery image."""
        images = list(self.images.all())  # uses prefetched images when available; featured ones sort first
        featured = next((i for i in images if i.is_featured), None)
        if featured:
            return featured.image
        if self.main_image:
            return self.main_image
        return images[0].image if images else None

    def images_for_colour(self, colour):
        """Gallery for one colour. Images with no colour are shared by every colour."""
        return self.images.filter(Q(metal_colour=colour) | Q(metal_colour__isnull=True))


class ProductVariation(TimeStampedModel):
    """One sellable version of a variable product, e.g. "Yellow Gold / Oval / Size 6"."""

    class Availability(models.TextChoices):
        STOCK = "stock", "Sell from stock (buyable while stock > 0)"
        MADE_TO_ORDER = "made_to_order", "Made to order (buyable even when stock is 0)"
        UNAVAILABLE = "unavailable", "Not available (shown, but cannot be bought)"

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variations")
    name = models.CharField("Variation name", max_length=150, blank=True,
                            help_text="Optional, e.g. “Rose Gold / 18K / Size 7”. Empty = made from its options.")
    attribute_values = models.ManyToManyField(AttributeValue, related_name="variations")
    sku = models.CharField("SKU", max_length=60, unique=True)
    regular_price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.00"))])
    sale_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True,
                                     validators=[MinValueValidator(Decimal("0.00"))],
                                     help_text="Leave empty if this variation is not on sale.")
    stock_quantity = models.PositiveIntegerField(default=0)
    availability = models.CharField(max_length=20, choices=Availability.choices, default=Availability.STOCK)
    image = models.ImageField(upload_to="products/variations/", blank=True, validators=[validate_image_size],
                              help_text="Shown when a customer selects this variation.")
    description = models.TextField(
        blank=True, help_text="Optional. Shown on the product page when a customer chooses this variation.")
    sale_start = models.DateTimeField("Sale starts", null=True, blank=True)
    sale_end = models.DateTimeField("Sale ends", null=True, blank=True)
    weight = models.DecimalField("Weight (g)", max_digits=8, decimal_places=2, null=True, blank=True)
    dimensions = models.CharField(max_length=120, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField("Active", default=True)

    class Meta:
        ordering = ["sort_order", "id"]
        indexes = [models.Index(fields=["product", "is_active"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(sale_price__isnull=True) | Q(sale_price__lt=models.F("regular_price")),
                name="variation_sale_below_regular",
            ),
        ]

    def __str__(self):
        label = self.label
        return f"{self.product.name} — {label}" if label else f"{self.product.name} ({self.sku})"

    def clean(self):
        if self.sale_price is not None and self.regular_price is not None and self.sale_price >= self.regular_price:
            raise ValidationError({"sale_price": "Sale price must be lower than the regular price."})
        check_sale_dates(self.sale_start, self.sale_end)

    def save(self, *args, **kwargs):
        if self.sku:
            self.sku = self.sku.strip().upper()
        super().save(*args, **kwargs)

    @property
    def sorted_values(self):
        return sorted(self.attribute_values.all(), key=lambda v: (v.attribute.sort_order, v.attribute.name))

    @property
    def label(self):
        """e.g. "Metal Colour: Yellow Gold · Ring Size: 6" (stored on order lines)."""
        if not self.pk:
            return ""
        return " · ".join(f"{v.attribute.name}: {v.value}" for v in self.sorted_values)

    @property
    def display_name(self):
        return self.name or self.label

    @property
    def is_on_sale(self):
        return sale_is_running(self.sale_price, self.regular_price, self.sale_start, self.sale_end)

    @property
    def current_price(self):
        return self.sale_price if self.is_on_sale else self.regular_price

    @property
    def gallery(self):
        """This variation's own photos: its main image first, then its gallery."""
        photos = [self.image] if self.image else []
        return photos + [g.image for g in self.gallery_images.all()]

    @property
    def main_photo(self):
        """For the bag and orders: the variation's own photo, else the first photo of its gallery, else the first
        product gallery photo of its colour. None when there is none (never another colour's photo)."""
        from .media import colour_key

        if self.gallery:
            return self.gallery[0]
        colours = {colour_key(v.value) for v in self.attribute_values.all() if v.attribute.display == "swatches"}
        return next((i.image for i in self.product.images.all()
                     if i.metal_colour_id and colour_key(i.metal_colour.name) in colours), None)

    @property
    def is_purchasable(self):
        if not self.is_active or self.availability == self.Availability.UNAVAILABLE:
            return False
        return self.availability == self.Availability.MADE_TO_ORDER or self.stock_quantity > 0

    def can_supply(self, quantity):
        return self.is_purchasable and (self.availability == self.Availability.MADE_TO_ORDER
                                        or self.stock_quantity >= quantity)

    @property
    def availability_label(self):
        if not self.is_active or self.availability == self.Availability.UNAVAILABLE:
            return "Not available"
        if self.stock_quantity > 0:
            return "Low stock" if self.stock_quantity <= 3 else "In stock"
        return "Made to order" if self.availability == self.Availability.MADE_TO_ORDER else "Out of stock"


class VariationImage(models.Model):
    """Extra photos of one variation (e.g. the Rose Gold gallery), shown when the customer chooses it."""

    variation = models.ForeignKey(ProductVariation, on_delete=models.CASCADE, related_name="gallery_images")
    image = models.ImageField(upload_to="products/variations/gallery/", validators=[validate_image_size])
    alt_text = models.CharField(max_length=200, blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"Photo of {self.variation}"


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    metal_colour = models.ForeignKey(
        MetalColour, null=True, blank=True, on_delete=models.SET_NULL, related_name="product_images",
        help_text="Leave empty if this image applies to every colour.",
    )
    image = models.ImageField(upload_to="products/gallery/", validators=[validate_image_size])
    alt_text = models.CharField(max_length=200, blank=True)
    is_featured = models.BooleanField(
        "Featured image", default=False,
        help_text="Shown first: on product cards and as the first picture on the product page.")
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_featured", "sort_order", "id"]
        indexes = [models.Index(fields=["product", "metal_colour"])]

    def __str__(self):
        colour = self.metal_colour or "all colours"
        return f"{self.product.name} – {colour} #{self.sort_order}"

    def save(self, *args, **kwargs):
        if not self.alt_text and self.product_id:
            colour = f" in {self.metal_colour}" if self.metal_colour_id else ""
            self.alt_text = f"{self.product.name}{colour}"[:200]
        super().save(*args, **kwargs)
        if self.is_featured:  # only one featured image per product
            ProductImage.objects.filter(product_id=self.product_id, is_featured=True).exclude(pk=self.pk) \
                .update(is_featured=False)

    def delete(self, *args, **kwargs):
        name = self.image.name
        super().delete(*args, **kwargs)
        from apps.website.media_files import delete_file  # (website imports products)
        delete_file(name)  # remove the file from media/ too, unless something else uses it


class ReviewQuerySet(models.QuerySet):
    def approved(self):
        return self.filter(status=Review.Status.APPROVED)

    def pending(self):
        return self.filter(status=Review.Status.PENDING)


class Review(TimeStampedModel):
    """A product review written by a real person.

    - source=CUSTOMER: submitted on the website by a customer (signed in or guest). Always starts PENDING;
      customers can never approve their own review.
    - source=ADMIN: typed in by staff in the dashboard (e.g. a review a customer sent by email).
      Shown in the dashboard with an "Admin-entered" badge and on the site as "Added by our team".
    Only APPROVED reviews are shown on the website. No review text is ever generated by the system.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    class Source(models.TextChoices):
        CUSTOMER = "customer", "Customer (website)"
        ADMIN = "admin", "Admin-entered"

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="reviews")
    user = models.ForeignKey("auth.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="reviews")
    name = models.CharField("Customer name", max_length=120, blank=True)
    email = models.EmailField(blank=True, help_text="Never shown on the website.")
    rating = models.PositiveSmallIntegerField(choices=[(i, f"{i} star{'s' if i > 1 else ''}") for i in range(5, 0, -1)])
    title = models.CharField(max_length=120)
    body = models.TextField("Review")
    photo = models.ImageField(
        "Photo (optional)", upload_to="reviews/", blank=True, validators=[validate_image_size],
        help_text="An optional photo sent with the review. Shown only after the review is approved.")
    review_date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.CUSTOMER, editable=False)
    created_by = models.ForeignKey("auth.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                   editable=False, help_text="Staff member who typed in an admin-entered review.")
    ip_hash = models.CharField(max_length=64, blank=True, editable=False)

    objects = ReviewQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["product", "user"], name="one_review_per_customer_per_product"),
            models.CheckConstraint(condition=Q(rating__gte=1) & Q(rating__lte=5), name="rating_1_to_5"),
        ]

    def delete(self, *args, **kwargs):
        name = self.photo.name
        super().delete(*args, **kwargs)
        from apps.website.media_files import delete_file
        delete_file(name)

    def __str__(self):
        return f"{self.product.name} – {self.rating}★ by {self.display_name}"

    @property
    def display_name(self):
        if self.name:
            return self.name
        if self.user_id:
            return self.user.first_name or "Customer"
        return "Customer"

    @property
    def is_approved(self):
        return self.status == self.Status.APPROVED

    @property
    def is_admin_entered(self):
        return self.source == self.Source.ADMIN

    @property
    def is_verified_purchase(self):
        if not self.user_id:
            return False
        return self.product.order_items.filter(order__user_id=self.user_id).exclude(order__status="cancelled").exists()

    @property
    def stars(self):
        return "★" * self.rating + "☆" * (5 - self.rating)


class OriginalProductImport(models.Model):
    """One row per product imported from the original HTML (original-site/). It lets the import run again
    safely: it never creates a duplicate, never overwrites a product you've edited, never brings back a product
    you deleted, and never re-attaches an image you removed."""

    key = models.CharField(max_length=80, unique=True, help_text="Stable id of the product in the original HTML.")
    sku = models.CharField("SKU", max_length=60)
    product = models.OneToOneField(Product, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="original_import")
    imported_at = models.DateTimeField(auto_now_add=True)
    last_synced_at = models.DateTimeField(
        null=True, blank=True, help_text="The product's 'updated' time right after the import last touched it. "
                                         "If the product changed after this, it was edited and is left alone.")
    attached_files = models.JSONField(default=list, blank=True,
                                      help_text="Original image files already attached once (never re-attached).")

    class Meta:
        ordering = ["key"]
        verbose_name = "original product import"

    def __str__(self):
        return f"{self.key} → {self.product or 'deleted'}"

    @property
    def product_was_edited(self):
        return bool(self.product and self.last_synced_at and self.product.updated_at > self.last_synced_at)
