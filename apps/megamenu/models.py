"""
The mega menu, managed in Dashboard › Mega menu.

    NavLink (the header link, apps.website)  ←  MegaMenu  →  MegaMenuColumn  →  MegaMenuItem

- MegaMenu belongs to one header link. The header links themselves stay in Dashboard › Menus & footer links.
- MegaMenuColumn is one column: links, round pictures, or a promotional picture.
- MegaMenuItem is one link. It opens products (any mix of the shop's own category, tag, shape, gemstone, colour …),
  a page of the website, or an address you type.

Nothing about products is copied here: shapes, gemstones and colours are the shop's attribute values.
"""
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils.http import urlencode

from apps.products.models import AttributeValue, Category, Tag, unique_slugify, validate_image_size
from apps.products.stone_filters import GROUPS, LABELS
from apps.website.models import NavLink, Page

from .library import picture_url, validate_picture
from .links import is_safe_url, validate_menu_url


class MegaMenu(models.Model):
    name = models.CharField(max_length=80, help_text="Only shown in the dashboard, e.g. “Engagement rings”.")
    nav_link = models.OneToOneField(
        NavLink, verbose_name="Opens from", null=True, blank=True, on_delete=models.SET_NULL, related_name="mega_menu",
        limit_choices_to={"location": "header"},
        help_text="The header link this menu belongs to. Empty = the menu is not shown.")
    is_active = models.BooleanField("Shown on the website", default=True)

    class Meta:
        ordering = ["nav_link__sort_order", "name"]

    def __str__(self):
        return self.name


class MegaMenuColumn(models.Model):
    class Kind(models.TextChoices):
        LINKS = "links", "List of links (with optional icons)"
        IMAGES = "images", "Round pictures with labels"
        PROMO = "promo", "Promotional picture with text"

    menu = models.ForeignKey(MegaMenu, on_delete=models.CASCADE, related_name="columns")
    heading = models.CharField(max_length=80, blank=True)
    kind = models.CharField("Type", max_length=10, choices=Kind.choices, default=Kind.LINKS)
    width = models.PositiveSmallIntegerField(
        default=24, validators=[MinValueValidator(10), MaxValueValidator(100)],
        help_text="Compared with the other columns: 40 is twice as wide as 20.")
    pictures_per_row = models.PositiveSmallIntegerField(
        default=5, validators=[MinValueValidator(2), MaxValueValidator(6)], help_text="Round pictures only.")
    picture_size = models.PositiveSmallIntegerField(
        "Picture size (pixels)", default=46, validators=[MinValueValidator(32), MaxValueValidator(96)],
        help_text="Round pictures only.")
    button_label = models.CharField(
        max_length=80, blank=True, help_text="A bold link with an arrow under the column, e.g. “View all shapes”.")
    button_url = models.CharField("Button address", max_length=300, blank=True, validators=[validate_menu_url])
    button_new_tab = models.BooleanField("Open the button in a new tab", default=False)
    show_line = models.BooleanField("Line above the button", default=False)
    # Promotional picture
    promo_text = models.CharField("Promotional text", max_length=120, blank=True)
    promo_highlight = models.CharField("Promotional text in gold", max_length=60, blank=True)
    image = models.ImageField("Promotional picture", upload_to="megamenu/", blank=True, validators=[validate_image_size])
    library_image = models.CharField("…or a picture of the website", max_length=120, blank=True,
                                     validators=[validate_picture], help_text="Used when no picture is uploaded.")
    image_position = models.CharField(
        "Part of the picture to show", max_length=10, default="center",
        choices=[("center", "Centre"), ("left", "Left"), ("right", "Right"), ("top", "Top"), ("bottom", "Bottom")])
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField("Shown", default=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return self.heading or self.promo_text or self.get_kind_display()

    def clean(self):
        if self.button_label and not self.button_url:
            raise ValidationError({"button_url": "Add the address the button opens."})

    @property
    def image_url(self):
        return self.image.url if self.image else picture_url(self.library_image)

    @property
    def safe_button_url(self):
        return self.button_url if is_safe_url(self.button_url) else ""


class MegaMenuItem(models.Model):
    class Destination(models.TextChoices):
        PRODUCTS = "products", "Products (category, shape, gemstone …)"
        PAGE = "page", "A page of the website"
        URL = "url", "An address you type"

    class BuiltInPage(models.TextChoices):
        SHOP = "products:shop", "Shop — all jewellery"
        APPOINTMENT = "appointments:book", "Book an appointment"
        CONTACT = "contact", "Contact"
        FAQS = "faqs", "FAQs"
        JOURNAL = "blog:list", "Journal"
        ABOUT = "about", "About"

    class Icon(models.TextChoices):
        NONE = "", "— none —"
        RING = "ring", "Ring with diamond"
        RING_GEM = "ring-gem", "Ring with gemstone"
        DIAMOND = "diamond", "Diamond"
        DIAMOND_GOLD = "diamond-gold", "Coloured diamond"
        GEM = "gem", "Gemstone"
        SPARKLE = "sparkle", "Sparkle"
        CALENDAR = "calendar", "Calendar"
        CHAT = "chat", "Speech bubble"
        STAR = "star", "Star"
        PENCIL = "pencil", "Pencil"

    column = models.ForeignKey(MegaMenuColumn, on_delete=models.CASCADE, related_name="items")
    title = models.CharField(max_length=80)
    slug = models.SlugField(max_length=120, unique=True, blank=True,
                            help_text="Web address of its product page: /collection/<slug>/. Empty = made from the title.")
    page_title = models.CharField(
        "Heading of its product page", max_length=120, blank=True,
        help_text="e.g. “Round engagement rings”. Also the title in Google. Empty = the item title.")
    description = models.CharField(max_length=300, blank=True,
                                   help_text="Optional. Shown under the heading of its product page and used by Google.")
    image = models.ImageField("Picture", upload_to="megamenu/", blank=True, validators=[validate_image_size])
    library_image = models.CharField("…or a picture of the website", max_length=120, blank=True,
                                     validators=[validate_picture], help_text="Used when no picture is uploaded.")
    icon = models.CharField(max_length=20, choices=Icon.choices, blank=True)
    icon_image = models.ImageField("…or upload an icon", upload_to="megamenu/icons/", blank=True,
                                   validators=[validate_image_size], help_text="A small square PNG or WebP.")

    destination = models.CharField("Opens", max_length=10, choices=Destination.choices, default=Destination.PRODUCTS)
    category = models.ForeignKey(Category, verbose_name="Product category", null=True, blank=True,
                                 on_delete=models.SET_NULL, related_name="+")
    tag = models.ForeignKey(Tag, verbose_name="Product tag", null=True, blank=True, on_delete=models.SET_NULL,
                            related_name="+")
    shape = models.ForeignKey(AttributeValue, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    gemstone = models.ForeignKey(AttributeValue, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    colour = models.ForeignKey(AttributeValue, verbose_name="Stone colour", null=True, blank=True,
                               on_delete=models.SET_NULL, related_name="+")
    diamond_type = models.ForeignKey(AttributeValue, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    style = models.ForeignKey(AttributeValue, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    label = models.CharField("Only show", max_length=12, blank=True, choices=[("", "— all —"), *LABELS.items()])
    page = models.ForeignKey(Page, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                             verbose_name="Website page")
    built_in_page = models.CharField("…or a built-in page", max_length=30, choices=BuiltInPage.choices, blank=True)
    custom_url = models.CharField("Address", max_length=300, blank=True, validators=[validate_menu_url],
                                  help_text="e.g. /shop/?label=sale or https://…")
    open_in_new_tab = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField("Shown", default=True)

    class Meta:
        ordering = ["sort_order", "id"]

    # item field -> parameter of the shop's filters
    FILTER_FIELDS = {"shape": "shape", "gemstone": "stone", "colour": "stone_colour", "diamond_type": "diamond",
                     "style": "style", "tag": "tag"}
    RELATED = ("category", "tag", "shape", "gemstone", "colour", "diamond_type", "style", "page")

    def __str__(self):
        return self.title

    def clean(self):
        if self.destination == self.Destination.URL and not self.custom_url:
            raise ValidationError({"custom_url": "Type the address this item opens."})
        if self.destination == self.Destination.PAGE and not (self.page_id or self.built_in_page):
            raise ValidationError({"page": "Choose a page, or a built-in page below."})
        for field, param in self.FILTER_FIELDS.items():
            value = getattr(self, field)
            if field != "tag" and value is not None and not GROUPS[param].owns(value.attribute):
                raise ValidationError({field: f"“{value.value}” is not one of the shop's {GROUPS[param].title.lower()} options."})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slugify(self, self.page_title or self.title, max_length=120)
        super().save(*args, **kwargs)

    def filters(self):
        """The shop filters of this item, e.g. {"shape": "round", "diamond": "natural"}."""
        found = {param: getattr(self, field).slug for field, param in self.FILTER_FIELDS.items() if getattr(self, field)}
        if self.label:
            found["label"] = self.label
        return found

    def shop_url(self, filters=None):
        """The normal shop / category page with the given filters switched on."""
        base = reverse("products:category", args=[self.category.slug]) if self.category else reverse("products:shop")
        filters = self.filters() if filters is None else filters
        return f"{base}?{urlencode(filters)}" if filters else base

    @property
    def has_own_page(self):
        """Products chosen by filters get their own page. A plain category simply opens the page it already has."""
        return self.destination == self.Destination.PRODUCTS and bool(self.filters() or self.page_title)

    @property
    def url(self):
        if self.destination == self.Destination.URL:
            return self.custom_url if is_safe_url(self.custom_url) else reverse("home")
        if self.destination == self.Destination.PAGE:
            if self.page:
                return self.page.get_absolute_url()
            return reverse(self.built_in_page) if self.built_in_page in self.BuiltInPage.values else reverse("home")
        return reverse("megamenu:collection", args=[self.slug]) if self.has_own_page else self.shop_url()

    @property
    def image_url(self):
        return self.image.url if self.image else picture_url(self.library_image)
