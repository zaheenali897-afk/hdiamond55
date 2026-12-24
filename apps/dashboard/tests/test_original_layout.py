"""The homepage and product page use the markup of the owner's original index.html / singleproduct.html, and
pictures copied to static/images/ appear in their original places automatically."""
import io
import re
import shutil
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.orders.models import Order
from apps.products.models import DiamondShape, MetalColour, Product, RingSize
from apps.products.tests.helpers import MediaTestMixin, make_image
from apps.website import image_sync
from apps.website.models import FAQ, ContentCard, HomePage, HomeProductCard, NavLink, PaymentIcon, SiteSettings

User = get_user_model()
ORIGINAL = Path(__file__).resolve().parents[3] / "original-site" / "index.html"
CHECKOUT = {"full_name": "Sam Doe", "email": "sam@test.com", "phone": "0770", "line1": "1 Street", "city": "London",
            "postcode": "EC1N 8DL", "country": "United Kingdom", "payment_method": "cod", "billing_same_as_shipping": "on"}


def original_image_names():
    names = set(re.findall(r'src="([^"]+\.(?:jpg|png|webp|avif))"', ORIGINAL.read_text(encoding="utf-8")))
    return sorted(names | {"hero.avif", "gemstone-ring-emerald.jpg"})  # added since: the "Gemstone rings" card


class PicturesFolderMixin(MediaTestMixin):
    """An empty, temporary static/images/ folder for each test."""

    def setUp(self):
        super().setUp()
        self.pictures = Path(tempfile.mkdtemp(prefix="hd-pictures-"))
        self.addCleanup(shutil.rmtree, self.pictures, ignore_errors=True)
        override = override_settings(ORIGINAL_IMAGES_DIR=self.pictures)
        override.enable()
        self.addCleanup(override.disable)
        image_sync.reset()
        self.addCleanup(image_sync.reset)

    def copy_pictures(self, names=None):
        for n, name in enumerate(names or original_image_names()):
            fmt = {"jpg": "JPEG", "png": "PNG", "webp": "WEBP", "avif": "AVIF"}[name.rsplit(".", 1)[1]]
            Image.new("RGB", (30, 30), (n * 5 % 255, 120, 80)).save(self.pictures / name, fmt)


class OriginalLayoutTests(PicturesFolderMixin, TestCase):
    def setUp(self):
        super().setUp()
        call_command("setup_site", stdout=io.StringIO())

    def test_setup_loads_the_original_homepage_content(self):
        self.assertEqual(HomeProductCard.objects.filter(section="favourites").count(), 4)
        self.assertEqual(HomeProductCard.objects.filter(section="new").count(), 4)
        fav = list(HomeProductCard.objects.filter(section="favourites").values_list("product__sku", "image_file"))
        self.assertEqual(fav, [("005-ROUND", "style-trilogy-BUG4BXa5.jpg"), ("005-ROUND", "style-solitaire-DcJlKLWm.jpg"),
                               ("005-ROUND", "style-marquise-solitaire-BMyuQTwq.jpg"), ("005-ROUND", "style-pear-solitaire-LAuvgEhw.jpg")])
        self.assertEqual(set(HomeProductCard.objects.filter(section="new").values_list("product__sku", flat=True)),
                         {"HD-VALERIA-OVAL-SOLITAIRE"})
        self.assertEqual(Product.objects.count(), 2)  # 8 cards, still only the 2 real products
        self.assertEqual(FAQ.objects.count(), 18)
        self.assertEqual(list(PaymentIcon.objects.values_list("image_file", flat=True)),
                         ["download (1).png", "download (2).png", "download.png", "ApplePay-BC3JqMN-.jpg"])
        self.assertEqual(DiamondShape.objects.get(name="Round").image_file, "round-DOH6jLY6.avif")
        self.assertEqual(MetalColour.objects.get(name="18K Rose Gold").image_file, "rose-gold.png")
        self.assertEqual(ContentCard.objects.filter(section="begin").first().image_file, "craftImg-CkY35JEe.jpg")
        self.assertEqual(SiteSettings.load().footer_contact_title, "Buying Guides")
        self.assertEqual(HomePage.load().hero_button1_text, "Shop engagement→")

    def test_homepage_uses_the_original_markup(self):
        html = self.client.get("/").content.decode()
        self.assertEqual(html.count('<div class="product" data-card data-href="/product/amelina-solitaire-engagement-ring/"'), 4)
        self.assertEqual(html.count('<div class="product-gallery" data-card data-href="/product/valeria-oval-solitaire-engagement-ring/"'), 4)
        self.assertEqual(html.count('class="ring-grid"'), 2)  # two rows of four, as in the original
        self.assertEqual(html.count('<ul id="accordion1">'), 2)
        self.assertEqual(html.count('<ul id="accordion2">'), 1)
        self.assertEqual(html.count("How long does making take?"), 18)
        self.assertIn('<button type="button" data-href="/shop/">Shop engagement→</button>', html)
        self.assertIn('<div class="book" data-href="/book-appointment/"', html)
        for label in ["Gold for Exchange", "Ring size guide", "Lab-grown diamond guide", "Privacy Policy",
                      "Cookies Policy", "Terms &amp; Conditions"]:
            self.assertIn(label, html)
        self.assertIn("data:image/gif;base64", html)  # pictures not copied yet: same size, no broken image
        self.assertNotIn("<a class=\"cta", html)
        # "Fresh from London" dots in the original order: gold, silver, rose
        new_row = html[html.index('class="container2"'):]
        dots = re.findall(r'background:(#[0-9A-F]{6})', new_row[:new_row.index("small-image2")])
        self.assertEqual(dots, ["#D4AF37", "#D9D9D9", "#E0A899"])

    def test_menu_links_to_unwritten_journal_articles_open_the_journal(self):
        html = self.client.get("/").content.decode()
        self.assertIn('<li><a href="/journal/">Lab-grown diamond guide</a></li>', html)
        self.assertEqual(self.client.get("/page/privacy-policy/").status_code, 200)

    def test_pictures_copied_later_appear_in_their_original_places(self):
        self.assertFalse(HomePage.load().hero_image)
        self.copy_pictures()
        html = self.client.get("/").content.decode()  # any page load notices the new files
        home, site = HomePage.load(), SiteSettings.load()
        self.assertTrue(home.hero_image and home.workshop_image and home.about_image and site.logo)
        self.assertIn(home.hero_image.url, html)
        self.assertTrue(all(c.image for c in ContentCard.objects.exclude(image_file="")))
        self.assertTrue(all(c.image for c in HomeProductCard.objects.all()))
        self.assertTrue(all(s.image for s in DiamondShape.objects.exclude(image_file="")))
        self.assertTrue(all(i.image for i in PaymentIcon.objects.all()))
        amelina = Product.objects.get(sku="005-ROUND")
        self.assertTrue(amelina.main_image)
        self.assertEqual(amelina.images.count(), 4)
        card = HomeProductCard.objects.filter(section="favourites").order_by("sort_order")[1]
        self.assertIn(card.image.url, html)
        self.assertIn("style-solitaire", card.image.name)
        self.assertNotIn("data:image/gif;base64", self.client.get("/").content.decode())

    def test_uploaded_pictures_are_never_replaced_and_removed_ones_never_return(self):
        home = HomePage.load()
        home.hero_image = make_image("my-hero.jpg")
        home.save()
        card = ContentCard.objects.filter(section="begin").first()
        self.copy_pictures(["craftImg-CkY35JEe.jpg"])
        self.client.get("/")
        card.refresh_from_db()
        self.assertTrue(card.image)
        card.image = None
        card.save()  # removed in the dashboard
        self.copy_pictures()  # the folder changes again
        self.client.get("/")
        card.refresh_from_db()
        home.refresh_from_db()
        self.assertFalse(card.image)
        self.assertIn("my-hero", home.hero_image.name)

    def test_setup_site_again_changes_nothing(self):
        before = (HomeProductCard.objects.count(), FAQ.objects.count(), PaymentIcon.objects.count(), NavLink.objects.count())
        call_command("setup_site", stdout=io.StringIO())
        self.assertEqual(before, (HomeProductCard.objects.count(), FAQ.objects.count(), PaymentIcon.objects.count(),
                                  NavLink.objects.count()))


class UpgradeFromEarlierVersionTests(PicturesFolderMixin, TestCase):
    def test_existing_site_gets_the_missing_original_content_once_without_losing_edits(self):
        call_command("setup_site", stdout=io.StringIO())
        # Make the database look like an earlier version: one FAQ, no product cards, no icon rows, no file names
        FAQ.objects.exclude(pk=FAQ.objects.order_by("pk").first().pk).delete()
        HomeProductCard.objects.all().delete()
        PaymentIcon.objects.all().delete()
        ContentCard.objects.update(image_file="")
        card = ContentCard.objects.filter(section="begin").first()
        ContentCard.objects.filter(pk=card.pk).update(title="My own title", image_file="")
        SiteSettings.objects.update(original_layout_version=0)
        call_command("setup_site", stdout=io.StringIO())
        self.assertEqual(FAQ.objects.count(), 18)
        self.assertEqual(HomeProductCard.objects.count(), 8)
        self.assertEqual(PaymentIcon.objects.count(), 4)
        card.refresh_from_db()
        self.assertEqual((card.title, card.image_file), ("My own title", "craftImg-CkY35JEe.jpg"))
        FAQ.objects.filter(group="buying").delete()  # deleted by the owner: stays deleted
        call_command("setup_site", stdout=io.StringIO())
        self.assertEqual(FAQ.objects.count(), 12)


class SizeNotKnownAndDashboardTests(PicturesFolderMixin, TestCase):
    def setUp(self):
        super().setUp()
        call_command("setup_site", stdout=io.StringIO())
        self.amelina = Product.objects.get(sku="005-ROUND")

    def test_i_dont_know_size_can_be_ordered(self):
        yellow = MetalColour.objects.get(name="18K Yellow Gold")
        self.client.post(reverse("cart:add", args=[self.amelina.pk]), {"colour": yellow.pk, "size": "unknown", "quantity": 1})
        self.assertContains(self.client.get(reverse("cart:detail")), "Size to be confirmed")
        self.client.post(reverse("orders:checkout"), CHECKOUT)
        self.assertEqual(Order.objects.get().items.get().ring_size, "To be confirmed")

    def test_no_size_chosen_is_still_refused(self):
        yellow = MetalColour.objects.get(name="18K Yellow Gold")
        r = self.client.post(reverse("cart:add", args=[self.amelina.pk]), {"colour": yellow.pk, "size": "", "quantity": 1},
                             follow=True)
        self.assertContains(r, "Please choose a ring size.")
        size = RingSize.objects.get(name="E")
        self.client.post(reverse("cart:add", args=[self.amelina.pk]), {"colour": yellow.pk, "size": size.pk, "quantity": 1})
        self.assertContains(self.client.get(reverse("cart:detail")), "Size E")

    def test_product_page_uses_the_original_markup(self):
        html = self.client.get(self.amelina.get_absolute_url()).content.decode()
        self.assertIn('<dd id="pdpSku">005-ROUND</dd>', html)
        self.assertIn('<p class="pdp-note">Choose your centre diamond to complete the design.</p>', html)
        self.assertIn('class="grid-tri"', html)  # the 1-2-3 steps bar of the original page stays
        self.assertIn('<option value="unknown">I don\'t know</option>', html)

    def test_dashboard_manages_homepage_product_cards(self):
        owner = User.objects.create_superuser("o@test.com", "o@test.com", "Owner-Pass-12345")
        self.client.force_login(owner)
        r = self.client.get(reverse("dashboard:resource_list", args=["home-products"]))
        self.assertContains(r, "Amelina Solitaire Engagement Ring")
        card = HomeProductCard.objects.filter(section="new").first()
        r = self.client.get(reverse("dashboard:resource_edit", args=["home-products", card.pk]))
        self.assertContains(r, 'name="image_file"')
        self.assertContains(r, 'name="swatch_colours"')
        r = self.client.post(reverse("dashboard:resource_add", args=["home-products"]), {
            "section": "favourites", "product": self.amelina.pk, "image_file": "", "text": "Another card",
            "swatch_colours": "", "sort_order": 9, "is_active": "on"})
        self.assertEqual(r.status_code, 302)
        self.assertNotContains(self.client.get("/"), "Another card")  # 5th card: the row shows 4 by default
        HomePage.objects.update(favourites_limit=5)
        self.assertContains(self.client.get("/"), "Another card")
        for slug in ["sections", "shapes", "colours", "payment-icons"]:
            first = {"sections": ContentCard, "shapes": DiamondShape, "colours": MetalColour,
                     "payment-icons": PaymentIcon}[slug].objects.first()
            self.assertContains(self.client.get(reverse("dashboard:resource_edit", args=[slug, first.pk])), 'name="image_file"')
