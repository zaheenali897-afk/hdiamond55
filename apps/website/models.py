"""
Website content managed from the dashboard.

- SiteSettings: one row, used on every page (logo, top bar, contact details, footer, colours).
- HomePage: one row, all homepage headings, texts, buttons and section images.
- ContentCard: repeatable cards for homepage sections (features strip, "three ways to begin",
  "what we make", ring styles, promo banners, making-path steps).
- NavLink: header menu and the three footer link columns.
- FAQ, PaymentIcon.
- HomeSection also has two rows for the header and the footer of every page (kinds site_header and site_footer): their
  design. Their texts are in SiteSettings, their links in NavLink. HomeSection.on_page leaves these two out.
- HomeSection: the ORDER, visibility and design of every homepage section, plus your own extra sections. The
  tables hold what is LIVE; HomeDraft holds unpublished changes and HomeRevision earlier versions (homepage/).
- MediaAsset: the picture library of the homepage editor.
- SystemPage: editable heading/intro/image/SEO text for built-in pages (shop, product, journal…).
- Page + PageBlock: your own pages (privacy, about…) built from text, image and button blocks.
- CustomStyle: global / per-page CSS with draft → preview → publish, and revision history.
- ContactMessage: messages sent through the contact form.
"""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

from apps.products.models import validate_image_size


class SingletonModel(models.Model):
    """A table that always has exactly one row (pk=1)."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        pass  # never delete the single row

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


def img(upload_to):
    return models.ImageField(upload_to=upload_to, blank=True, validators=[validate_image_size])


class SiteSettings(SingletonModel):
    site_name = models.CharField(max_length=100, default="H Diamond Jewellery")
    logo = img("site/")
    favicon = img("site/")
    # Top announcement bar
    announcement_left = models.CharField(max_length=150, blank=True, default="Free UK delivery & returns")
    announcement_center = models.CharField(max_length=150, blank=True, default="33 Hatton Garden, London EC1N 8DL")
    header_button_text = models.CharField(max_length=40, default="BOOK APPOINTMENT")
    header_button_url = models.CharField(max_length=200, default="/book-appointment/")
    # Contact
    phone = models.CharField(max_length=40, default="+44 7947 540103")
    email = models.EmailField(default="info@hdiamondjewellery.co.uk")
    address = models.CharField(max_length=200, default="33 Hatton Garden, 3rd Floor, Unit 32, London EC1N 8DL")
    opening_hours = models.CharField(max_length=200, default="Mon–Sat 9.30am – 5.30pm | Sun 10:00am – 3:30pm")
    opening_hours_note = models.CharField(max_length=120, blank=True, default="Bank holidays — closed")
    # Footer
    footer_col1_title = models.CharField(max_length=60, default="Our Workshop")
    footer_col2_title = models.CharField(max_length=60, default="Customer Care")
    footer_col3_title = models.CharField(max_length=60, default="Buying Guides")
    footer_contact_title = models.CharField(max_length=60, default="Visit Us")
    footer_button_text = models.CharField(max_length=40, default="Book appointment")
    footer_note = models.CharField(
        max_length=250, blank=True,
        default="H Diamond Jewellery designs and finishes pieces at H Diamond Workshop, 33 Hatton Garden. Appointments by arrangement.",
    )
    copyright_text = models.CharField(max_length=120, default="Copyright 2026 H Diamond Jewellery.")
    credit_text = models.CharField(max_length=120, blank=True, default="Web Designed & Developed By Avenque Ltd")
    # Social
    facebook_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    tiktok_url = models.URLField(blank=True)
    pinterest_url = models.URLField(blank=True)
    youtube_url = models.URLField(blank=True)
    # Shop rules
    shipping_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0, help_text="0 = free delivery")
    free_shipping_over = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    prices_note = models.CharField(max_length=60, blank=True, default="Prices exclude VAT")
    show_coupon_field = models.BooleanField(
        "Show coupon code box in bag & checkout", default=False,
        help_text="Turn on only when you run a promotion with codes from Dashboard › Coupons.")
    # Product page buttons & information (shown on every product page; editable in Site settings)
    whatsapp_number = models.CharField(
        "WhatsApp number", max_length=40, blank=True, default="+44 7947 540103",
        help_text="International format, e.g. +44 7947 540103. Empty = no WhatsApp button.")
    whatsapp_message = models.CharField(
        max_length=200, blank=True, default="Hello, I'm interested in {product}",
        help_text="First message of the WhatsApp chat. {product} is replaced by the product name.")
    add_to_bag_text = models.CharField("“Add to bag” button", max_length=40, default="Add to bag")
    choose_stone_text = models.CharField("“Choose your stone” button", max_length=40, default="Choose your stone")
    appointment_button_text = models.CharField("“Book appointment” button", max_length=40, default="Book appointment")
    call_button_text = models.CharField("“Call us” button", max_length=40, default="Call us")
    whatsapp_button_text = models.CharField("“WhatsApp” button", max_length=40, default="WhatsApp")
    wishlist_button_text = models.CharField("“Add to wishlist” button", max_length=40, default="Add to wishlist")
    size_guide_text = models.CharField(max_length=120, blank=True, default="If you don't know your ring size,",
                                       help_text="Shown under the ring-size list.")
    size_guide_link_text = models.CharField(max_length=60, blank=True, default="check our chart")
    size_guide_url = models.CharField(max_length=200, blank=True, default="/journal/ring-size-guide/")
    shipping_info = models.TextField(
        "Shipping & handling (all products)", blank=True,
        default="Free UK delivery & returns. Every piece is sent insured from our Hatton Garden workshop.",
        help_text="Shown in “Shipping & handling” on product pages. A product can have its own text.")
    returns_info = models.TextField(
        "Returns policy (all products)", blank=True,
        default="30 day returns. Complimentary resize and lifetime aftercare from the same workshop.",
        help_text="Shown in “Returns policy” on product pages. A product can have its own text.")
    # Colours
    colour_navy = models.CharField(max_length=7, default="#1D2B4A")
    colour_gold = models.CharField(max_length=7, default="#B8955D")
    colour_cream = models.CharField(max_length=7, default="#F7F5F1")
    colour_dark_navy = models.CharField(max_length=7, default="#152238")
    # Set by `setup_site` after it loaded the original content once, so deleted content never comes back.
    initial_content_loaded = models.BooleanField(default=False, editable=False)
    original_layout_version = models.PositiveIntegerField(default=0, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "site settings"

    def __str__(self):
        return "Site settings"

    @property
    def social_links(self):
        pairs = [("facebook", self.facebook_url), ("instagram", self.instagram_url), ("tiktok", self.tiktok_url),
                 ("pinterest", self.pinterest_url), ("youtube", self.youtube_url)]
        return [(name, url) for name, url in pairs if url]


class HomePage(SingletonModel):
    # Hero
    hero_eyebrow = models.CharField(max_length=100, default="Engagement · Hatton Garden")
    hero_heading = models.CharField(max_length=100, default="Engagement Rings in")
    hero_heading_italic = models.CharField(max_length=100, blank=True, default="Hatton Garden")
    hero_text = models.TextField(blank=True, default=(
        "A ring for the moment that lasts. Certified diamonds, hand-finished settings, and a private London "
        "appointment — so the piece you choose feels as certain as the yes."))
    hero_image = img("home/")
    hero_button1_text = models.CharField(max_length=40, default="Shop engagement→")
    hero_button1_url = models.CharField(max_length=200, default="/shop/")
    hero_button2_text = models.CharField(max_length=40, blank=True, default="Book a visit")
    hero_button2_url = models.CharField(max_length=200, blank=True, default="/book-appointment/")
    # Section headings
    begin_eyebrow = models.CharField(max_length=60, default="Begin here")
    begin_title = models.CharField(max_length=120, default="Three ways to begin")
    make_title = models.CharField(max_length=120, default="What we make")
    make_subtitle = models.CharField(max_length=250, blank=True, default="Five pieces we make most often — engagement rings, wedding bands, and everyday gold.")
    styles_title = models.CharField(max_length=120, default="Settings with presence")
    styles_subtitle = models.CharField(max_length=250, blank=True, default="Clean lines, quiet detail, and proportions that sit well on the hand. Pick a style, then make it yours.")
    shapes_title = models.CharField(max_length=120, default="Shape is the first decision")
    favourites_eyebrow = models.CharField(max_length=60, blank=True, default="Selected for the tray")
    favourites_title = models.CharField(max_length=120, default="Engagement favourites")
    favourites_text = models.CharField(max_length=250, blank=True, default="A shortlist of settings our clients ask for most. Try them in person, or reserve one with a diamond we source for you.")
    favourites_button_text = models.CharField(max_length=60, blank=True, default="See all engagement rings")
    favourites_button_url = models.CharField(max_length=200, blank=True, default="/shop/")
    favourites_limit = models.PositiveSmallIntegerField("Cards shown in “Engagement favourites”", default=4)
    favourites_category = models.ForeignKey(
        "products.Category", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="Used when the row has no homepage product cards: show products of this category "
                  "(empty = products ticked “Featured”).")
    # Workshop / appointment section
    workshop_eyebrow = models.CharField(max_length=60, default="H Diamond Workshop")
    workshop_title = models.CharField(max_length=120, default="Made in our own workshop.")
    workshop_text = models.TextField(blank=True, default=(
        "We do not send your ring away. It is designed and finished at H Diamond Workshop, our own bench in "
        "Hatton Garden — setting, finishing, and hallmarking under one roof."))
    workshop_points = models.TextField(blank=True, help_text="One bullet point per line.", default=(
        "Our workshop is at 33 Hatton Garden, London EC1N 8DL.\nYou can sit with the maker and see the piece take shape.\n"
        "Natural diamonds, lab-grown diamonds, and coloured gemstones.\nMetal, profile, and engraving chosen with you on the bench.\n"
        "Written timelines, insured delivery, and aftercare from the same workshop."))
    workshop_image = img("home/")
    workshop_button_text = models.CharField(max_length=60, default="Visit the workshop")
    workshop_button_url = models.CharField(max_length=200, default="/book-appointment/")
    workshop_footnote_title = models.CharField(max_length=60, blank=True, default="Private appointments")
    workshop_footnote = models.CharField(max_length=150, blank=True, default="H Diamond Workshop · 33 Hatton Garden · Tuesday to Saturday")
    # New this season
    new_eyebrow = models.CharField(max_length=60, blank=True, default="New this season")
    new_title = models.CharField(max_length=120, default="Fresh from London")
    new_text = models.CharField(max_length=250, blank=True, default="Recent finishes and stones our clients are choosing right now — available to view or order.")
    new_button_text = models.CharField(max_length=60, blank=True, default="Browse new pieces")
    new_button_url = models.CharField(max_length=200, blank=True, default="/shop/?label=new")
    new_limit = models.PositiveSmallIntegerField("Cards shown in “Fresh from London”", default=4)
    new_category = models.ForeignKey(
        "products.Category", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="Used when the row has no homepage product cards: show products of this category "
                  "(empty = products ticked “New arrival”).")
    # Plan your visit banner
    visit_eyebrow = models.CharField(max_length=60, default="33 Hatton Garden, London")
    visit_title = models.CharField(max_length=120, default="Plan your visit")
    visit_text = models.CharField(max_length=250, blank=True, default="Complimentary appointments in Hatton Garden or by video. Bring a sketch, a photo, or simply a budget.")
    visit_button_text = models.CharField(max_length=60, default="Book a visit")
    visit_button_url = models.CharField(max_length=200, default="/book-appointment/")
    # Making path
    making_title = models.CharField(max_length=120, default="The making path")
    making_text = models.TextField(blank=True, default="Every commission follows the same calm route: talk, stone, design, approve, make, wear. In Hatton Garden or on a video call — the standard is the same.")
    making_button_text = models.CharField(max_length=60, default="Start with a consultation")
    making_button_url = models.CharField(max_length=200, default="/book-appointment/")
    # About
    about_title = models.CharField(max_length=120, default="A London jewellery house")
    about_text = models.TextField(blank=True, help_text="Leave a blank line between paragraphs.", default=(
        "H Diamond Jewellery is based at 33 Hatton Garden — London’s historic jewellery quarter — where stones are still chosen by eye and gold is finished by hand.\n\n"
        "We keep certified diamonds and gemstones on site, and a salon of settings you can try before anything is made for you.\n\n"
        "People come to us for engagement rings, wedding bands, and jewellery they plan to keep. One workshop. One standard.\n\n"
        "Begin online or book a visit. Either way, the piece leaves the same bench."))
    about_image = img("home/")
    about_button_text = models.CharField(max_length=60, default="Read our story")
    about_button_url = models.CharField(max_length=200, default="/journal/")
    faq_title = models.CharField(max_length=120, default="Questions, answered")
    design = models.JSONField(default=dict, blank=True, editable=False)  # design of the whole homepage (homepage/)

    class Meta:
        verbose_name = verbose_name_plural = "homepage"

    def __str__(self):
        return "Homepage"

    @property
    def hero_lines(self):
        """The two lines of the hero heading. A small word at the end of the first ("Engagement Rings in") moves to
        the second, so it reads "Engagement Rings / in Hatton Garden" at every width."""
        first, second = self.hero_heading.strip(), self.hero_heading_italic.strip()
        start, _, last = first.rpartition(" ")
        if start and second and last.lower() in {"a", "an", "at", "by", "for", "from", "in", "of", "on", "the", "to", "with"}:
            return start, f"{last} {second}"
        return first, second

    @property
    def workshop_point_list(self):
        return [p.strip() for p in self.workshop_points.splitlines() if p.strip()]

    @property
    def about_paragraphs(self):
        return [p.strip() for p in self.about_text.split("\n\n") if p.strip()]


class ContentCard(models.Model):
    class Section(models.TextChoices):
        FEATURES = "features", "Feature strip (icons under hero)"
        BEGIN = "begin", "Three ways to begin"
        MAKE = "make", "What we make"
        STYLES = "styles", "Ring styles grid"
        PROMO = "promo", "Promotional banners (two-up)"
        MAKING = "making", "Making path steps (accordion)"

    section = models.CharField(max_length=20, choices=Section.choices, db_index=True)
    title = models.CharField(max_length=120)
    text = models.TextField(blank=True)
    image = img("cards/")
    image_file = models.CharField(
        "Original image file", max_length=200, blank=True,
        help_text="File name in static/images/ (e.g. round-DOH6jLY6.avif). When that file is there and no picture is "
                  "uploaded, it is added automatically.")
    icon = models.CharField(
        max_length=60, blank=True,
        help_text="Feature strip: line-return, line-shield, line-medal, line-truck, line-heart, line-resize, "
                  "line-gift or line-diamond. A Font Awesome class also works, e.g. fa-solid fa-truck-fast.")
    button_text = models.CharField(max_length=60, blank=True)
    url = models.CharField("Link URL", max_length=200, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    extras = models.JSONField(default=dict, blank=True, editable=False)  # more content, see homepage/schema.py
    design = models.JSONField(default=dict, blank=True, editable=False)  # this card's own design

    class Meta:
        ordering = ["section", "sort_order", "id"]

    def __str__(self):
        return f"{self.get_section_display()}: {self.title}"


class NavLink(models.Model):
    class Location(models.TextChoices):
        HEADER = "header", "Header menu"
        FOOTER_1 = "footer_1", "Footer column 1"
        FOOTER_2 = "footer_2", "Footer column 2"
        FOOTER_3 = "footer_3", "Footer column 3"
        FOOTER_BOTTOM = "footer_bottom", "Footer bottom row (legal)"

    location = models.CharField(max_length=20, choices=Location.choices, db_index=True)
    label = models.CharField(max_length=60)
    url = models.CharField(max_length=200, help_text="e.g. /shop/category/engagement-rings/ or https://…")
    open_in_new_tab = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    design = models.JSONField(default=dict, blank=True, editable=False)  # own design, set in the header/footer editor

    class Meta:
        ordering = ["location", "sort_order", "id"]

    def __str__(self):
        return f"{self.get_location_display()}: {self.label}"


class FAQ(models.Model):
    class Group(models.TextChoices):
        ORDERS = "orders", "Orders & visits"
        DIAMONDS = "diamonds", "Diamonds & gems"
        BUYING = "buying", "Buying with us"

    group = models.CharField(max_length=20, choices=Group.choices, default=Group.ORDERS)
    question = models.CharField(max_length=200)
    answer = models.TextField()
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    design = models.JSONField(default=dict, blank=True, editable=False)  # own design, set in the homepage editor

    class Meta:
        ordering = ["group", "sort_order", "id"]
        verbose_name = "FAQ"

    def __str__(self):
        return self.question


class PaymentIcon(models.Model):
    name = models.CharField(max_length=60)
    image = models.ImageField(upload_to="payments/", blank=True, validators=[validate_image_size])
    image_file = models.CharField(
        "Original image file", max_length=200, blank=True,
        help_text="File name in static/images/ (e.g. round-DOH6jLY6.avif). When that file is there and no picture is "
                  "uploaded, it is added automatically.")
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    design = models.JSONField(default=dict, blank=True, editable=False)  # own design, set in the footer editor

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return self.name


class Page(models.Model):
    """Your own pages: privacy policy, terms, delivery & returns, about…
    Body text first, then any number of blocks (headings, text, images, image + text, buttons)."""

    title = models.CharField(max_length=150)
    slug = models.SlugField(max_length=160, unique=True)
    intro = models.CharField(max_length=300, blank=True, help_text="Optional line under the title.")
    image = models.ImageField(upload_to="pages/", blank=True, validators=[validate_image_size],
                              help_text="Optional header image.")
    body = models.TextField(blank=True, help_text="Leave a blank line between paragraphs. Lines starting with ## become headings.")
    meta_description = models.CharField(max_length=300, blank=True, help_text="Search-engine description (optional).")
    is_published = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("page", kwargs={"slug": self.slug})

    @property
    def blocks(self):
        return text_blocks(self.body)


def text_blocks(body):
    out = []
    for para in [p.strip() for p in (body or "").split("\n\n") if p.strip()]:
        if para.startswith("## "):
            out.append(("h", para[3:]))
        else:
            out.append(("p", para))
    return out


class PageBlock(models.Model):
    class Kind(models.TextChoices):
        HEADING = "heading", "Heading"
        TEXT = "text", "Text"
        IMAGE = "image", "Image"
        IMAGE_TEXT = "image_text", "Image + text"
        BUTTON = "button", "Button"

    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name="content_blocks")
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.TEXT)
    heading = models.CharField(max_length=200, blank=True)
    text = models.TextField(blank=True)
    image = models.ImageField(upload_to="pages/blocks/", blank=True, validators=[validate_image_size])
    button_text = models.CharField(max_length=60, blank=True)
    button_url = models.CharField(max_length=200, blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"{self.get_kind_display()} block on {self.page}"

    @property
    def paragraphs(self):
        return [p.strip() for p in self.text.split("\n\n") if p.strip()]


class OnPageManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().exclude(kind__in=HomeSection.PARTS)


class HomeSection(models.Model):
    """One section of the homepage. Built-in sections keep the original design (their texts are edited
    under Dashboard › Homepage); custom sections are your own additions."""

    class Kind(models.TextChoices):
        HERO = "hero", "Hero banner"
        FEATURES = "features", "Feature strip (icons)"
        BEGIN = "begin", "Three ways to begin"
        MAKE = "make", "What we make"
        STYLES = "styles", "Ring styles grid"
        SHAPES = "shapes", "Diamond shapes strip"
        FAVOURITES = "favourites", "Engagement favourites (featured products)"
        WORKSHOP = "workshop", "Workshop section"
        NEW = "new", "New this season (new-arrival products)"
        PROMO = "promo", "Promotional banners"
        VISIT = "visit", "Plan your visit banner"
        MAKING = "making", "The making path"
        ABOUT = "about", "About / London jewellery house"
        FAQ = "faq", "FAQ section"
        CATEGORIES = "categories", "Product categories (from your categories)"
        TESTIMONIALS = "testimonials", "Testimonials (approved customer reviews)"
        PRODUCTS = "custom_products", "Product section (product cards)"
        CUSTOM_BANNER = "custom_banner", "Custom: banner (heading, text, button)"
        CUSTOM_IMAGE_TEXT = "custom_image_text", "Custom: image + text"
        CUSTOM_TEXT = "custom_text", "Custom: text"
        CUSTOM_GALLERY = "custom_gallery", "Custom: image gallery"
        CUSTOM_HERO = "custom_hero", "Custom: hero banner"
        CUSTOM_CARDS = "custom_cards", "Custom: feature cards"
        CUSTOM_ICONS = "custom_icons", "Custom: icon grid"
        CUSTOM_TESTIMONIALS = "custom_testimonials", "Custom: testimonials"
        CUSTOM_FAQ = "custom_faq", "Custom: questions & answers"
        CUSTOM_CONTENT = "custom_content", "Custom: free content"
        SITE_HEADER = "site_header", "Header"
        SITE_FOOTER = "site_footer", "Footer"

    BUILT_IN = ["hero", "features", "begin", "make", "styles", "shapes", "favourites", "workshop", "new", "promo",
                "visit", "making", "about", "faq", "categories", "testimonials"]
    HIDDEN_BY_DEFAULT = ["categories", "testimonials"]
    PARTS = ["site_header", "site_footer"]  # on every page, not in the list of the homepage's sections
    CARD_SECTIONS = {"features", "begin", "make", "styles", "promo", "making"}
    # The two original product rows: their texts, category and card count are stored in HomePage under this prefix.
    PRODUCT_ROWS = {"favourites": "favourites", "new": "new"}
    COLUMNS = [(n, str(n)) for n in range(1, 7)]

    class Source(models.TextChoices):
        MANUAL = "manual", "Only the products I choose"
        FEATURED = "featured", "Featured jewellery (products ticked “Featured”)"
        NEW_ARRIVALS = "new_arrivals", "New arrivals (products ticked “New arrival”)"
        BEST_SELLERS = "best_sellers", "Best sellers (products ticked “Best seller”)"
        READY_TO_SHIP = "ready_to_ship", "Ready to ship (products in stock now)"
        CATEGORY = "category", "Products of a category"

    class Layout(models.TextChoices):
        ROW = "row", "Heading and button above the cards (like Engagement Favourites)"
        SIDE = "side", "Text beside the cards (like Fresh from London)"
        CENTRED = "centred", "Centred heading, cards, button underneath"

    class Spacing(models.TextChoices):
        COMPACT = "compact", "Compact"
        NORMAL = "", "Normal"
        SPACIOUS = "spacious", "Spacious"

    kind = models.CharField(max_length=30, choices=Kind.choices)
    admin_title = models.CharField("Name in dashboard", max_length=120, blank=True)
    is_visible = models.BooleanField("Visible on homepage", default=True)
    sort_order = models.PositiveIntegerField(default=0)
    anchor = models.SlugField("Anchor (for links like /#workshop)", max_length=60, blank=True)
    background_colour = models.CharField(max_length=7, blank=True, help_text="Leave empty to keep the original background.")
    background_image = models.ImageField(upload_to="home/sections/", blank=True, validators=[validate_image_size],
                                         help_text="Optional. Covers the section background.")
    # Used by custom sections (built-in sections take their texts from Dashboard › Homepage)
    eyebrow = models.CharField(max_length=100, blank=True)
    heading = models.CharField(max_length=200, blank=True)
    text = models.TextField(blank=True, help_text="Leave a blank line between paragraphs.")
    image = models.ImageField(upload_to="home/sections/", blank=True, validators=[validate_image_size])
    button_text = models.CharField(max_length=60, blank=True)
    button_url = models.CharField(max_length=200, blank=True)
    text_colour = models.CharField(max_length=7, blank=True, help_text="Leave empty to keep the normal text colours.")
    spacing = models.CharField("Space above and below", max_length=10, choices=Spacing.choices, blank=True, default="")
    # Product sections: which products, and what each card shows
    source = models.CharField(
        "Fill automatically with", max_length=20, choices=Source.choices, default=Source.MANUAL,
        help_text="Used only while no products are chosen below. Products you choose always come first.")
    category = models.ForeignKey(
        "products.Category", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="For “Products of a category”. Includes its sub-categories.")
    product_limit = models.PositiveSmallIntegerField(
        "Number of cards shown", default=4, validators=[MinValueValidator(1), MaxValueValidator(24)],
        help_text="If you choose more products than this, only the first ones are shown.")
    layout = models.CharField("Product layout", max_length=10, choices=Layout.choices, default=Layout.ROW)
    columns_desktop = models.PositiveSmallIntegerField("Columns on computers", choices=COLUMNS, null=True, blank=True)
    columns_tablet = models.PositiveSmallIntegerField("Columns on tablets", choices=COLUMNS[:4], null=True, blank=True)
    columns_mobile = models.PositiveSmallIntegerField("Columns on phones", choices=COLUMNS[:2], null=True, blank=True)
    show_title = models.BooleanField("Product title", default=True)
    show_price = models.BooleanField("Price", default=True)
    show_wishlist = models.BooleanField("Wishlist heart", default=True)
    show_swatches = models.BooleanField("Metal colour selector", default=True)
    show_thumbs = models.BooleanField("Gallery thumbnails", default=True)
    show_extra_images = models.BooleanField(
        "Additional product images", default=True,
        help_text="On: every photo of the chosen colour. Off: only its first four photos.")
    show_badge = models.BooleanField("Product badge (Sale / New)", default=True)
    hover_effect = models.BooleanField("Image hover effect", default=False, help_text="The photo enlarges slightly.")
    is_draft = models.BooleanField("Never published yet", default=False, editable=False)
    extras = models.JSONField(default=dict, blank=True, editable=False)  # more content, see homepage/schema.py
    design = models.JSONField(default=dict, blank=True, editable=False)

    objects = models.Manager()   # with the header and the footer
    on_page = OnPageManager()    # the sections of the homepage

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return self.admin_title or (self.heading if self.kind == self.Kind.PRODUCTS else "") or self.get_kind_display()

    @property
    def shows_products(self):
        return self.kind == self.Kind.PRODUCTS or self.kind in self.PRODUCT_ROWS

    def cards(self):
        """The product cards chosen for this section (the original rows' cards are found by the row's name)."""
        if self.kind in self.PRODUCT_ROWS:
            return HomeProductCard.objects.filter(section=self.kind)
        return HomeProductCard.objects.filter(home_section_id=self.pk) if self.pk else HomeProductCard.objects.none()

    @property
    def style(self):
        """CSS for the section's wrapper: background, text colour and columns (values are validated when saved)."""
        css = []
        if self.background_colour:
            css.append(f"background-color:{self.background_colour}")
        if self.text_colour:
            css.append(f"--hs-text:{self.text_colour}")
        for name, value in (("d", self.columns_desktop), ("t", self.columns_tablet), ("m", self.columns_mobile)):
            if value:
                css.append(f"--cols-{name}:{value}")
        return ";".join(css)

    @property
    def css_classes(self):
        css = []
        if self.text_colour:
            css.append("hs-has-text")
        if self.spacing:
            css.append(f"hs-space-{self.spacing}")
        for name, value in (("d", self.columns_desktop), ("t", self.columns_tablet), ("m", self.columns_mobile)):
            if value:
                css.append(f"hs-cols-{name}")
        if self.shows_products and self.hover_effect:
            css.append("hs-hover")
        if own := (self.extras or {}).get("css_class"):
            css.append(own)
        css.append(f"hs-{self.pk}")  # the section's own CSS (homepage/styles.py)
        return " ".join(css)

    @property
    def is_builtin(self):
        return self.kind in self.BUILT_IN

    @property
    def is_part(self):
        return self.kind in self.PARTS

    @property
    def template_name(self):
        return f"frontend/home_sections/{self.kind}.html"

    @property
    def dom_id(self):
        return self.anchor or f"section-{self.pk}"

    @property
    def paragraphs(self):
        return [p.strip() for p in self.text.split("\n\n") if p.strip()]

    @classmethod
    def ensure_builtins(cls):
        """Make sure every built-in section has a row (structure only — no business data)."""
        existing = set(cls.objects.filter(kind__in=cls.BUILT_IN).values_list("kind", flat=True))
        for i, kind in enumerate(cls.BUILT_IN):
            if kind not in existing:
                cls.objects.create(kind=kind, sort_order=(i + 1) * 10, is_visible=kind not in cls.HIDDEN_BY_DEFAULT,
                                   anchor={"workshop": "workshop", "faq": "faqs"}.get(kind, ""))

    @classmethod
    def ensure_parts(cls):
        """The rows of the header and the footer: {kind: row}. Until they are designed they are empty."""
        found = {s.kind: s for s in cls.objects.filter(kind__in=cls.PARTS).order_by("-pk")}  # the oldest one, should there be two
        return {kind: found.get(kind) or cls.objects.create(kind=kind) for kind in cls.PARTS}


class HomeSectionImage(models.Model):
    section = models.ForeignKey(HomeSection, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="home/gallery/", validators=[validate_image_size])
    alt_text = models.CharField(max_length=200, blank=True)
    caption = models.CharField(max_length=200, blank=True)
    link_url = models.CharField(max_length=200, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    design = models.JSONField(default=dict, blank=True, editable=False)  # own design, set in the homepage editor

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return self.caption or self.alt_text or f"Image {self.pk}"


class HomeDraft(models.Model):
    """Unpublished changes of one homepage section (no section = the design of the whole homepage)."""

    section = models.OneToOneField(HomeSection, null=True, blank=True, on_delete=models.CASCADE, related_name="draft")
    data = models.JSONField(default=dict)
    base = models.CharField(max_length=64)  # fingerprint of the live version the draft was started from
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")


class HomeRevision(models.Model):
    """A version of a homepage section that was live, kept so it can be restored."""

    KEEP = 30  # per section

    section = models.ForeignKey(HomeSection, null=True, blank=True, on_delete=models.CASCADE, related_name="revisions")
    data = models.JSONField(default=dict)
    note = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-pk"]


class MediaAsset(models.Model):
    """A picture of the homepage editor's library. The file is in the normal media storage; smaller WebP copies
    (`variants`: {"640": name, …}) let phones download less."""

    file = models.ImageField(upload_to="library/", max_length=100, unique=True, validators=[validate_image_size])
    name = models.CharField(max_length=150, blank=True)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    variants = models.JSONField(default=dict, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-pk"]

    def __str__(self):
        return self.name or self.file.name


class SystemPage(models.Model):
    """Editable texts of the built-in pages (their layout and design stay as they are)."""

    class Key(models.TextChoices):
        SHOP = "shop", "Shop page"
        CATEGORY = "category", "Category pages"
        PRODUCT = "product", "Product detail page"
        JOURNAL = "journal", "Journal (blog) list"
        FAQ = "faq", "FAQ page"
        CONTACT = "contact", "Contact page"
        CART = "cart", "Bag page"
        CHECKOUT = "checkout", "Checkout page"
        APPOINTMENTS = "appointments", "Book appointment page"
        ACCOUNT = "account", "Customer account pages"
        LOGIN = "login", "Sign in page"
        REGISTER = "register", "Create account page"
        WISHLIST = "wishlist", "Wishlist page"

    # Start values = the original wording of each page (so nothing changes until you edit it).
    DEFAULTS = {
        "shop": {"eyebrow": "Hatton Garden collection", "heading": "All jewellery",
                 "intro": "Handcrafted in our London workshop. Choose your setting, metal and size."},
        "category": {"eyebrow": "Hatton Garden collection"},
        "product": {"step_labels": "Choose Setting\nChoose a Diamond\nComplete Ring"},
        "journal": {"eyebrow": "Stories from the bench", "heading": "Journal", "intro": "Guides, workshop notes and buying advice."},
        "faq": {"heading": "Questions, answered"},
        "contact": {"heading": "Contact us", "intro": "Questions about a ring, a repair or an order? Send us a message or book a visit.",
                    "button_text": "Book a visit", "button_url": "/book-appointment/"},
        "cart": {"heading": "Your bag"},
        "checkout": {"heading": "Checkout"},
        "appointments": {"eyebrow": "Complimentary consultation", "heading": "Book an appointment",
                         "intro": "Visit us in Hatton Garden or meet the maker on a video call. Bring a sketch, a photo, or simply a budget."},
        "account": {"eyebrow": "My account"},
        "login": {"eyebrow": "Welcome back", "heading": "Sign in"},
        "register": {"eyebrow": "Join us", "heading": "Create an account"},
        "wishlist": {"eyebrow": "Saved pieces", "heading": "Your wishlist"},
    }

    key = models.CharField(max_length=30, choices=Key.choices, unique=True)
    eyebrow = models.CharField("Small text above the heading", max_length=100, blank=True)
    heading = models.CharField(max_length=150, blank=True, help_text="Leave empty to use the automatic heading.")
    intro = models.TextField(blank=True, help_text="Short text shown under the heading.")
    image = models.ImageField(upload_to="pages/system/", blank=True, validators=[validate_image_size],
                              help_text="Optional banner image at the top of the page.")
    button_text = models.CharField(max_length=60, blank=True)
    button_url = models.CharField(max_length=200, blank=True)
    step_labels = models.TextField(blank=True, help_text="Product page only: the three step labels, one per line.")
    meta_title = models.CharField(max_length=150, blank=True)
    meta_description = models.CharField(max_length=300, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["key"]

    def __str__(self):
        return self.get_key_display()

    @classmethod
    def get(cls, key):
        obj, _ = cls.objects.get_or_create(key=key, defaults=cls.DEFAULTS.get(key, {}))
        return obj

    @property
    def steps(self):
        return [s.strip() for s in self.step_labels.splitlines() if s.strip()]


class CustomStyle(models.Model):
    """Extra CSS added on top of the original stylesheets — never replaces them.
    Each scope is only loaded on its own page(s), so CSS for one page cannot affect another."""

    class Scope(models.TextChoices):
        GLOBAL = "global", "Whole website (every public page)"
        HOME = "home", "Homepage"
        SHOP = "shop", "Shop page"
        CATEGORY = "category", "Category pages"
        PRODUCT = "product", "Product detail pages"
        PAGES = "pages", "All custom pages (privacy, about…)"
        PAGE = "page", "One custom page"
        JOURNAL = "journal", "Journal pages"
        FAQ = "faq", "FAQ page"
        CONTACT = "contact", "Contact page"
        CART = "cart", "Bag page"
        CHECKOUT = "checkout", "Checkout & order confirmation"
        ACCOUNT = "account", "Customer account pages (incl. sign in & register)"
        WISHLIST = "wishlist", "Wishlist page"
        APPOINTMENTS = "appointments", "Book appointment page"
        DASHBOARD = "dashboard", "Admin dashboard"

    scope = models.CharField(max_length=20, choices=Scope.choices)
    page = models.ForeignKey(Page, null=True, blank=True, on_delete=models.CASCADE, related_name="custom_styles",
                             help_text="Only for the “One custom page” scope.")
    css = models.TextField("Published CSS", blank=True)
    draft_css = models.TextField("Draft CSS", blank=True)
    is_active = models.BooleanField("Enabled", default=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["scope", "page__title"]
        constraints = [
            models.UniqueConstraint(fields=["scope"], condition=models.Q(page__isnull=True), name="one_style_per_scope"),
            models.UniqueConstraint(fields=["page"], condition=models.Q(page__isnull=False), name="one_style_per_page"),
        ]

    def __str__(self):
        if self.scope == self.Scope.PAGE and self.page_id:
            return f"Page: {self.page.title}"
        return self.get_scope_display()

    @property
    def has_unpublished_changes(self):
        return self.draft_css != self.css

    @staticmethod
    def safe(css):
        """CSS is inserted inside a <style> tag: stop it from closing that tag."""
        return (css or "").replace("</", "<\\/")


class CustomStyleRevision(models.Model):
    style = models.ForeignKey(CustomStyle, on_delete=models.CASCADE, related_name="revisions")
    css = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at", "-id"]


class ContactMessage(models.Model):
    name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=40, blank=True)
    subject = models.CharField(max_length=150, blank=True)
    message = models.TextField()
    is_read = models.BooleanField("Read", default=False)
    ip_hash = models.CharField(max_length=64, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name}: {self.subject or self.message[:40]}"


class HomeProductCard(models.Model):
    """One product card of a homepage product section: the original rows "Engagement favourites" and "Fresh from
    London" (`section`), or a product section added in Homepage management (`home_section`).

    Your original homepage shows four cards in each row, all for the same ring with a different main photo.
    A card points to a real product (so nothing is duplicated in the shop) and can have its own photo.
    If a row has no cards, the products ticked "Featured" / "New arrival" are shown instead."""

    class Section(models.TextChoices):
        FAVOURITES = "favourites", "Engagement favourites"
        NEW = "new", "New this season (Fresh from London)"

    section = models.CharField("Original row", max_length=20, choices=Section.choices, db_index=True, blank=True)
    home_section = models.ForeignKey(
        HomeSection, null=True, blank=True, on_delete=models.CASCADE, related_name="product_cards",
        verbose_name="Or your own product section", limit_choices_to={"kind": "custom_products"},
        help_text="A card belongs to one of the two original rows or to one of your own product sections.")
    product = models.ForeignKey("products.Product", on_delete=models.CASCADE, related_name="home_cards")
    image = img("home/cards/")
    image_file = models.CharField(
        "Original image file", max_length=200, blank=True,
        help_text="File name in static/images/. When that file is there and no picture is uploaded, it is added automatically.")
    text = models.CharField("Card text", max_length=300, blank=True,
                            help_text="Leave empty to use the product's short description.")
    swatch_colours = models.CharField(
        "Colour dots", max_length=200, blank=True,
        help_text="Metal colours shown on the card, in order, separated by commas (e.g. 18K Yellow Gold, 18K White Gold). "
                  "Leave empty to show the product's colours.")
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    design = models.JSONField(default=dict, blank=True, editable=False)  # own design, set in the homepage editor

    class Meta:
        ordering = ["section", "sort_order", "id"]
        constraints = [
            models.CheckConstraint(
                condition=(models.Q(home_section__isnull=True) & ~models.Q(section=""))
                | (models.Q(home_section__isnull=False) & models.Q(section="")),
                name="home_card_in_one_section"),
            models.UniqueConstraint(fields=["home_section", "product"], name="home_card_product_once_per_section",
                                    condition=models.Q(home_section__isnull=False)),
        ]

    def __str__(self):
        return f"{self.get_section_display() or self.home_section}: {self.product}"

    def clean(self):
        if bool(self.section) == bool(self.home_section_id):
            raise ValidationError({"section": "Choose one place: an original row, or one of your own product sections."})

    @property
    def card_text(self):
        return self.text or self.product.short_description or self.product.name

    @property
    def picture(self):
        return self.image or self.product.display_image

    @property
    def colours(self):
        """The card's colour dots: the ones listed in "Colour dots" (in that order), else the product's."""
        names = [n.strip().lower() for n in self.swatch_colours.split(",") if n.strip()]
        product_colours = list(self.product.metal_colours.all())
        if not names:
            return product_colours
        by_name = {c.name.lower(): c for c in product_colours}
        return [by_name[n] for n in names if n in by_name]


class AutoAttachedImage(models.Model):
    """Remembers every picture that was added automatically from static/images/, so a picture you remove
    in the dashboard is never added back."""

    key = models.CharField(max_length=255, unique=True)
    attached_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.key
