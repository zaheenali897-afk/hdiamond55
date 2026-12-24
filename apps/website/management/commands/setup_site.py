"""
Load the website CONTENT and STRUCTURE of the original HTML site — once.

    python manage.py setup_site                  # first-time content (runs only once)
    python manage.py setup_site --attach-images  # attach images from static/images/ to EMPTY image fields

What this command creates (only the first time, and only if that kind of content is empty):
  - Site settings and homepage texts (taken from the original index.html)
  - Homepage cards (feature strip, "three ways to begin", "what we make", ring styles,
    promo banners, making-path steps) — the exact texts of the original HTML
  - Header menu and footer links, the one FAQ from the original HTML
  - Catalogue STRUCTURE: categories, metal colours, diamond shapes, UK ring sizes
  - Draft (unpublished) legal pages, and an "About" page using the original About text

  - The PRODUCTS shown in your original HTML (original-site/index.html + singleproduct.html), via
    `import_original_products`: run once, never duplicated, never overwriting your edits (see that command)

What this command NEVER creates — by design (see README "Strict data control"):
  any other products, product variations, customers, orders, payments, reviews, appointments, coupons.
Those are only ever created by a human: you in the dashboard, or a real customer on the website.
`python manage.py setup_site --no-products` skips the product import.

It never overwrites anything you edited, and once it has run it does nothing again — so deleting a
card, link or category in the dashboard is permanent (it will not come back on the next start).
"""
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.products.models import Category, DiamondShape, MetalColour, RingSize
from apps.website import image_sync
from apps.website.models import FAQ, ContentCard, HomePage, HomeProductCard, NavLink, Page, PaymentIcon, SiteSettings

IMAGES = Path(settings.ORIGINAL_IMAGES_DIR)
LAYOUT_VERSION = 6  # version of the one-time "add what is missing" steps below

# ---------------------------------------------------------------------------
# Content copied from the original index.html / singleproduct.html
# ---------------------------------------------------------------------------
FEATURES = [
    ("30 Day Returns", "fa-solid fa-arrow-rotate-left"), ("Ethically Guided", "fa-regular fa-heart"),
    ("Free UK Delivery", "fa-solid fa-truck-fast"), ("Certified Diamonds", "fa-solid fa-shield-halved"),
    ("Lifetime Aftercare", "fa-solid fa-award"), ("Complimentary Resize", "fa-solid fa-circle-minus"),
    ("Gift Presentation", "fa-solid fa-gift"), ("Hatton Garden Makers", "fa-regular fa-gem"),
]
BEGIN_TEXT = ("Start with a silhouette you love, then select metal and stone. "
              "We make it to your size in about eight weeks.")
# The original HTML repeats the same card three times with different photos. Edit them in
# Dashboard › Homepage management.
BEGIN = [("Build your ring", BEGIN_TEXT, "Choose a setting →", "/shop/", img)
         for img in ("craftImg-CkY35JEe.jpg", "section1-Dwb_nXRA.jpg", "section3-BH-GDSTR.jpg")]
MAKE = [
    ("Engagement rings", "A setting chosen with you, finished to your size.", "/shop/category/engagement-rings/", "rings-u3EETvOH.jpg"),
    ("Wedding bands", "Plain and diamond bands made to sit together.", "/shop/category/wedding-rings/", "EngagementRings-DAiNypbU.jpg"),
    ("Bracelets", "Bangles and diamond lines that sit close to the wrist.", "/shop/category/bracelets/", "bangles3-Da9xDtB_.jpg"),
    ("Pendants", "A single stone or a small halo, set on a fine chain.", "/shop/category/pendants/", "pendant-BZu2gO-9.jpg"),
    ("Earrings", "Studs, hoops, and drops, ready or made to order.", "/shop/category/earrings/", "earings-C_ntDQOL.jpg"),
]
STYLES = [("Solitaire", "style-solitaire-DcJlKLWm.jpg"), ("Halo", "style-halo-Bde213B0.jpg"),
          ("Hidden halo", "style-hidden-halo-DO8bVEAS.jpg"), ("Trilogy", "style-trilogy-BUG4BXa5.jpg"),
          ("Side Stone", "style-side-stone-BaBvrEwo.jpg"), ("Oval", "style-oval-solitaire-DRBGw_g_.jpg"),
          ("Pear", "style-pear-solitaire-LAuvgEhw.jpg"), ("Marquise", "style-marquise-solitaire-BMyuQTwq.jpg")]
PROMO = [
    ("Coloured diamonds", "Yellow, pink, and rarer hues chosen for tone as much as sparkle. We design the setting around the stone so the colour leads.",
     "Shop coloured diamonds", "/shop/category/diamonds/", "craftImg-CkY35JEe.jpg"),
    ("Gemstone rings", "Sapphire, emerald, and one-of-a-kind stones. Each ring is drawn in response to the gem — never forced into a stock mould.",
     "Shop gemstones", "/shop/category/gemstones/", "gemstone-ring-emerald.jpg"),
]
MAKING = [
    ("H Diamond Workshop", "We have our own workshop in Hatton Garden. Goldsmiths set, finish, and hallmark each piece on site — nothing is sent away to be made."),
    ("Clear choices", "We explain stone options, certificates, and metals in plain language so you can decide with confidence."),
    ("Responsible sourcing", "Natural and lab-grown diamonds are offered with transparent origin and grading documentation."),
    ("From sketch to box", "Consultation, design, sourcing, approvals, and hand-finishing — tracked with you at each stage."),
    ("Your references welcome", "Bring a sketch, a screenshot, or a family piece. We translate it into something that fits your hand and budget."),
    ("After you take it home", "Cleaning, checks, resizing guidance, and long-term care advice come with every commission."),
]
LINKS = {
    "header": [("Home", "/"), ("Engagement Rings", "/shop/category/engagement-rings/"),
               ("Wedding Rings", "/shop/category/wedding-rings/"), ("Diamonds", "/shop/category/diamonds/"),
               ("Gemstones", "/shop/category/gemstones/"), ("Gold for Exchange", "/page/gold-for-exchange/"),
               ("Workshop", "/#workshop")],
    "footer_1": [("Our Workshop", "/#workshop"), ("What we offer", "/shop/"), ("Book a visit", "/book-appointment/"),
                 ("Contact", "/contact/"), ("Ring size guide", "/journal/ring-size-guide/"),
                 ("Gold for Exchange", "/page/gold-for-exchange/")],
    "footer_2": [("Help & FAQs", "/faqs/"), ("Cancellation & returns", "/page/delivery-and-returns/"),
                 ("Delivery", "/page/delivery-and-returns/"), ("Resizing", "/faqs/"),
                 ("Payment options", "/faqs/"), ("Lifetime care", "/faqs/")],
    "footer_3": [("Help & guides", "/journal/"), ("Journal", "/journal/"),
                 ("Engagement ring guide", "/journal/engagement-ring-guide/"), ("Ring size guide", "/journal/ring-size-guide/"),
                 ("Lab-grown diamond guide", "/journal/lab-grown-diamond-guide/"), ("Create your own", "/book-appointment/")],
    "footer_bottom": [("Privacy Policy", "/page/privacy-policy/"), ("Cookies Policy", "/page/cookies-policy/"),
                      ("Terms & Conditions", "/page/terms-and-conditions/")],
}
ABOUT_TEXT = (
    "H Diamond Jewellery is based at 33 Hatton Garden — London’s historic jewellery quarter — where stones are still chosen by eye and gold is finished by hand.\n\n"
    "We keep certified diamonds and gemstones on site, and a salon of settings you can try before anything is made for you.\n\n"
    "People come to us for engagement rings, wedding bands, and jewellery they plan to keep. One workshop. One standard.\n\n"
    "Begin online or book a visit. Either way, the piece leaves the same bench.")
DRAFT_NOTE = "Draft — write your final wording here, then tick “Published”."
DRAFT_PAGES = [("Privacy Policy", "privacy-policy"), ("Cookies Policy", "cookies-policy"),
               ("Terms & Conditions", "terms-and-conditions"), ("Delivery & Returns", "delivery-and-returns"),
               ("Gold for Exchange", "gold-for-exchange")]
CATEGORIES = [("Engagement Rings", True), ("Wedding Rings", True), ("Diamonds", True), ("Gemstones", True),
              ("Bracelets", False), ("Pendants", False), ("Earrings", False)]
COLOURS = [("18K Yellow Gold", "#D4AF37", "gold (1).png"), ("18K Rose Gold", "#E0A899", "rose-gold.png"),
           ("18K White Gold", "#D9D9D9", "silver.png")]
SHAPES = [("Heart", "heart-BjYDuJQn.avif"), ("Asscher", "assher-DaKihMrb.avif"), ("Oval", "oval-CKxhBbmx.avif"),
          ("Marquise", "marquise-ByCOzXsJ.avif"), ("Pear", "pear-BSXEHcJh.avif"), ("Princess", "princess-DBlY3MEg.avif"),
          ("Radiant", "radiant-u9IkdX02.avif"), ("Round", "round-DOH6jLY6.avif"), ("Emerald", "emarald-Dumfj-50.avif"),
          ("Cushion", "cushion-BmMf6nKG.avif")]
PAYMENT_ICONS = image_sync.PAYMENT_ICONS
OLD_PAYMENT_NAMES = {"Payment card 1": "download (1).png", "Payment card 2": "download (2).png",
                     "Payment card 3": "download.png", "Apple Pay": "ApplePay-BC3JqMN-.jpg"}
# The FAQ of the original homepage: three columns, each with the same question six times (as in your HTML).
# Edit the questions and answers in Dashboard › FAQ.
FAQ_QUESTION = "How long does making take?"
FAQ_ANSWER = "Most made-to-order rings take around 6–8 weeks. Ready-to-wear pieces can leave much sooner after sizing."
FAQ_GROUPS = ["orders", "diamonds", "buying"]
CARD_IMAGES = {"begin": [r[4] for r in BEGIN], "make": [r[3] for r in MAKE], "styles": [r[1] for r in STYLES],
               "promo": [r[4] for r in PROMO]}


class Command(BaseCommand):
    help = "Load the original website content once (never creates products, customers, orders or reviews)."

    def add_arguments(self, parser):
        parser.add_argument("--attach-images", action="store_true",
                            help="Attach files from static/images/ to image fields that are still EMPTY.")
        parser.add_argument("--no-products", action="store_true",
                            help="Don't import the products from your original HTML (original-site/).")

    def handle(self, *args, **opts):
        self.missing, self.attached = set(), 0
        site = SiteSettings.load()
        first_run = not site.initial_content_loaded
        if first_run:
            with transaction.atomic():
                self.load_content()
                site = SiteSettings.load()
                site.initial_content_loaded = True
                site.footer_contact_title = "Buying Guides"  # as in your original HTML (editable in Site settings)
                site.save(update_fields=["initial_content_loaded", "footer_contact_title"])
            self.stdout.write(self.style.SUCCESS("Original website content loaded (no customers, orders, payments or reviews were created)."))
            opts["attach_images"] = True  # first run: also attach any images already copied
        else:
            self.stdout.write("Website content was already loaded earlier — nothing to do.")
        # The products shown in your original HTML are the starting catalogue. They are imported once (the
        # import never duplicates, never overwrites your edits and never re-creates a product you deleted).
        # With --attach-images, pictures copied to static/images/ since then are added to those products.
        from apps.products.models import OriginalProductImport
        if not opts.get("no_products") and (opts["attach_images"] or not OriginalProductImport.objects.exists()):
            call_command("import_original_products", stdout=self.stdout)
        site = SiteSettings.load()
        if site.original_layout_version < LAYOUT_VERSION:
            with transaction.atomic():
                if site.original_layout_version < 5:
                    self.apply_original_layout(first_run)
                if site.original_layout_version < 6:
                    self.add_variation_attributes()
                SiteSettings.objects.filter(pk=site.pk).update(original_layout_version=LAYOUT_VERSION)
        if opts["attach_images"]:
            self.attach_images()
            self.stdout.write(self.style.SUCCESS(f"{self.attached} image(s) attached to empty image fields."))
            if self.missing:
                self.stdout.write(self.style.WARNING(
                    f"{len(self.missing)} image file(s) not found in static/images/ (copy them there, then run "
                    "`python manage.py setup_site --attach-images`):\n  " + ", ".join(sorted(self.missing))))
        # Diamond shapes are managed as the “Diamond Shape” attribute: copy any new shapes / pictures into it.
        from apps.products.models import Attribute, AttributeValue, DiamondShape, Product
        from apps.products.shapes import sync_diamond_shapes
        sync_diamond_shapes(Attribute, AttributeValue, DiamondShape, Product)
        if first_run:
            from django.apps import apps

            from apps.megamenu.default_menus import load_default_menus
            load_default_menus(apps.get_model)

    # ------------------------------------------------------------------ content
    def load_content(self):
        SiteSettings.load()
        HomePage.load()

        def cards(section, rows):
            if ContentCard.objects.filter(section=section).exists():
                return
            files = CARD_IMAGES.get(section, [])
            for i, row in enumerate(rows):
                title, text, button, url = (row + ("", "", ""))[:4]
                ContentCard.objects.create(section=section, title=title, text=text, button_text=button, url=url,
                                           sort_order=i, image_file=files[i] if i < len(files) else "")

        if not ContentCard.objects.filter(section="features").exists():
            for i, (title, icon) in enumerate(FEATURES):
                ContentCard.objects.create(section="features", title=title, icon=icon, sort_order=i)
        cards("begin", [(t, x, b, u) for t, x, b, u, _ in BEGIN])
        cards("make", [(t, x, "", u) for t, x, u, _ in MAKE])
        cards("styles", [(t, "", "", f"/shop/?q={t.split()[0].lower()}") for t, _ in STYLES])
        cards("promo", [(t, x, b, u) for t, x, b, u, _ in PROMO])
        cards("making", [(t, x) for t, x in MAKING])

        if not NavLink.objects.exists():
            for location, rows in LINKS.items():
                for i, (label, url) in enumerate(rows):
                    NavLink.objects.create(location=location, label=label, url=url, sort_order=i)

        if not FAQ.objects.exists():
            self.add_original_faqs()

        if not Page.objects.exists():
            for title, slug in DRAFT_PAGES:
                Page.objects.create(title=title, slug=slug, body=DRAFT_NOTE, is_published=False)
            Page.objects.create(title="A London jewellery house", slug="about", body=ABOUT_TEXT, is_published=True)

        if not Category.objects.exists():
            for i, (name, menu) in enumerate(CATEGORIES):
                Category.objects.create(name=name, sort_order=i, show_in_menu=menu)
        if not MetalColour.objects.exists():
            for i, (name, hex_code, filename) in enumerate(COLOURS):
                MetalColour.objects.create(name=name, hex_code=hex_code, sort_order=i, image_file=filename)
        if not DiamondShape.objects.exists():
            for i, (name, filename) in enumerate(SHAPES):
                DiamondShape.objects.create(name=name, sort_order=i, image_file=filename)
        if not RingSize.objects.exists():
            for i, letter in enumerate("DEFGHIJKLMNOPQRSTUVWXYZ"):
                for j, name in enumerate([letter, f"{letter} 1/2"]):
                    RingSize.objects.create(name=name, sort_order=i * 2 + j)

    # ------------------------------------------------------------------ original layout (once)
    def add_original_faqs(self, skip_first=False):
        for g, group in enumerate(FAQ_GROUPS):
            for i in range(6):
                if skip_first and g == 0 and i == 0:
                    continue
                FAQ.objects.create(group=group, sort_order=i, question=FAQ_QUESTION, answer=FAQ_ANSWER)

    def apply_original_layout(self, first_run):
        """Add what the original homepage shows and earlier versions didn't have. Runs once. It only ADDS
        missing things and fills empty "original image file" names; nothing you made or edited is changed."""
        for section, files in CARD_IMAGES.items():
            for card, filename in zip(ContentCard.objects.filter(section=section).order_by("sort_order", "id"), files):
                if not card.image_file:
                    ContentCard.objects.filter(pk=card.pk).update(image_file=filename)
        for name, _, filename in COLOURS:
            MetalColour.objects.filter(name=name, image_file="").update(image_file=filename)
        for name, filename in SHAPES:
            DiamondShape.objects.filter(name=name, image_file="").update(image_file=filename)
        for name, filename in OLD_PAYMENT_NAMES.items():
            PaymentIcon.objects.filter(name=name, image_file="").update(image_file=filename)
        if not PaymentIcon.objects.exists():
            for i, (name, filename) in enumerate(PAYMENT_ICONS):
                PaymentIcon.objects.create(name=name, image_file=filename, sort_order=i)
        # Earlier versions loaded only the first of the 18 FAQ entries of your homepage.
        faqs = list(FAQ.objects.all()[:2])
        if len(faqs) == 1 and faqs[0].question == FAQ_QUESTION and faqs[0].group == "orders":
            self.add_original_faqs(skip_first=True)
        self.add_home_product_cards()
        # Your original button text (earlier versions added a space before the arrow, which wraps the button).
        HomePage.objects.filter(hero_button1_text="Shop engagement →").update(hero_button1_text="Shop engagement→")

    def add_variation_attributes(self):
        """Ready-made attributes for VARIABLE products, made from your metal colours and ring sizes (catalogue
        structure only — no variations are ever created). Only when you have no attributes yet."""
        from apps.products.models import Attribute, AttributeValue
        from apps.products.variation_attributes import ensure_variation_attributes

        # Each one is added only if it is missing (earlier this skipped both as soon as "Diamond Shape" existed).
        ensure_variation_attributes(Attribute, AttributeValue, MetalColour, RingSize)

    def add_home_product_cards(self):
        """The 4 + 4 product cards of the original homepage, each pointing to the real (imported) product."""
        from apps.products.models import OriginalProductImport
        from apps.products.original_catalogue import load_catalogue

        if HomeProductCard.objects.exists():
            return
        try:
            catalogue = load_catalogue(Path(settings.BASE_DIR) / "original-site")
        except (OSError, ValueError):
            return
        for spec in catalogue:
            record = OriginalProductImport.objects.filter(key=spec.key, product__isnull=False).first()
            if not record:
                continue
            section = "favourites" if spec.is_featured else "new"
            for i, filename in enumerate(spec.card_mains):
                HomeProductCard.objects.create(section=section, product=record.product, image_file=filename,
                                               text=spec.short_description[:300], sort_order=i,
                                               swatch_colours=", ".join(spec.metal_colours))

    # ------------------------------------------------------------------ images
    def attach_images(self):
        """Attach files from static/images/ to EMPTY image places (the same as the automatic detection)."""
        self.attached += image_sync.sync_site_images(self.missing)
