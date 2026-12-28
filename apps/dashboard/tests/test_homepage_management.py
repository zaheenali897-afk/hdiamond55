"""Homepage management (product sections, cards, preview), “Variation images & gallery”, and what customers get from
them: cards with each colour's own photos, the colour carried to the product page, the right variation in the bag."""
import io
import json

from django.contrib.auth import get_user_model
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.dashboard.tests.helpers import shop_staff
from apps.products.models import (
    Attribute, AttributeValue, Category, MetalColour, Product, ProductImage, ProductVariation, VariationImage,
)
from apps.products.tests.helpers import MediaTestMixin
from apps.website.models import HomePage, HomeProductCard, HomeSection

User = get_user_model()


def picture(name="p.jpg", colour=(200, 150, 90), fmt="JPEG"):
    buf = io.BytesIO()
    Image.new("RGB", (30, 30), colour).save(buf, fmt)
    return SimpleUploadedFile(name, buf.getvalue())


class Base(MediaTestMixin, TestCase):
    def setUp(self):
        self.staff = shop_staff(User.objects.create_user("staff@test.com", "staff@test.com", "Staff-Pass-12345", is_staff=True))
        self.client.force_login(self.staff)
        self.shopper = Client()
        self.category = Category.objects.create(name="Rings")
        self.metal = Attribute.objects.create(name="Metal Colour", display="swatches")
        self.golds = {}
        for i, (name, code) in enumerate([("Yellow Gold", "#D4AF37"), ("Rose Gold", "#E0A899"), ("White Gold", "#D9D9D9")]):
            self.golds[name] = AttributeValue.objects.create(attribute=self.metal, value=name, colour=code, sort_order=i)
            MetalColour.objects.create(name=name, hex_code=code, sort_order=i)
        self.ring = self.make_ring("Luna")

    def make_ring(self, name, photos=2, **extra):
        """A variable product with three colours, each with its own price, stock and photos."""
        ring = Product.objects.create(name=name, sku=name.upper(), category=self.category, regular_price=100,
                                      product_type="variable", **extra)
        for i, (gold, value) in enumerate(self.golds.items()):
            var = ProductVariation.objects.create(product=ring, sku=f"{name.upper()}-{gold[0]}", regular_price=100 + i * 10,
                                                  stock_quantity=i + 1, sort_order=i)
            var.attribute_values.add(value)
            for n in range(photos):
                ProductImage.objects.create(product=ring, metal_colour=MetalColour.objects.get(name=gold), sort_order=n,
                                            image=picture(f"{name}-{gold[:4]}-{n}.jpg".lower().replace(" ", "")))
        ring.variation_attributes.add(self.metal)
        ring.sync_from_variations()
        return ring

    def section(self, **extra):
        values = {"kind": "custom_products", "heading": "Best Sellers", "sort_order": 5}
        return HomeSection.objects.create(**{**values, **extra})

    def document(self, section=None):
        """What the editor shows now (the draft, or the live version)."""
        name = reverse("dashboard:home_section_edit", args=[section.pk]) if section else reverse("dashboard:home_design")
        return self.client.get(name).context["editor"]["document"]

    def send(self, section, action="publish", document=None, design=None, cards=None, **content):
        """Change the document as the editor does and send it. content: heading=… (a field of the section)."""
        document = document or self.document(section)
        document["content"].update({k if ":" in k else f"section:{k}": v for k, v in content.items()})
        document["design"].update(design or {})
        if cards is not None:
            document["items"] = [{"key": f"new{p.pk}", "values": {"row:product": p.pk, "row:is_active": True}, "design": {}}
                                 for p in cards]
        name, args = ("section", [section.pk]) if section else ("design", [])
        kind = "preview" if action == "preview" else "draft"
        return self.client.post(reverse(f"dashboard:home_{name}_{kind}", args=args),
                                {"action": action, "document": document}, content_type="application/json")

    def row(self, section, client=None):
        page = (client or self.shopper).get("/")
        return next((s.row for s in page.context["sections"] if s.pk == section.pk), None)


class SectionAdminTests(Base):
    def test_create_edit_and_delete_a_section_without_touching_products(self):
        add = reverse("dashboard:home_section_add")
        self.assertContains(self.client.get(add), "Ready to ship")
        self.client.post(add, {"starter": "best_sellers"})
        section = HomeSection.objects.get(heading="", kind="custom_products")
        self.assertEqual(self.document(section)["content"]["section:heading"], "Best Sellers")
        self.assertNotContains(self.shopper.get("/"), "Best Sellers")  # not before it is published
        r = self.send(section, heading="Our gifts", eyebrow="For her", text="Small things.", button_text="See all",
                      button_url="/shop/", background_colour="#FFEEDD", text_colour="#112233", spacing="spacious",
                      columns_desktop="5", columns_tablet="3", columns_mobile="1", show_price=False, source="manual", cards=[self.ring])
        self.assertTrue(r.json().get("ok"))
        self.assertEqual([c.product for c in section.cards()], [self.ring])
        html = self.shopper.get("/").content.decode()
        for text in ("Our gifts", "For her", "Small things.", 'href="/shop/">See all</a>', "background-color:#FFEEDD",
                     "--hs-text:#112233", "hs-space-spacious", "--cols-d:5", "--cols-t:3", "--cols-m:1"):
            self.assertIn(text, html)
        self.assertNotIn('class="hs-price"', html)

        delete = reverse("dashboard:home_section_delete", args=[section.pk])
        self.assertContains(self.client.get(delete), "The products stay in your shop")
        self.assertTrue(HomeSection.objects.filter(pk=section.pk).exists())  # only asked so far
        self.client.post(delete)
        self.assertFalse(HomeSection.objects.filter(pk=section.pk).exists())
        self.assertTrue(Product.objects.filter(pk=self.ring.pk).exists())

    def test_sections_can_be_reordered_and_hidden(self):
        a, b = self.section(heading="First"), self.section(heading="Second", sort_order=6)
        self.shopper.get("/")
        order = list(HomeSection.objects.values_list("pk", flat=True))
        i, j = order.index(a.pk), order.index(b.pk)
        order[i], order[j] = order[j], order[i]
        url = reverse("dashboard:home_section_order")
        self.assertEqual(self.client.post(url, {"order": ",".join(map(str, order))}).json(), {"ok": True})
        self.assertEqual(list(HomeSection.objects.values_list("pk", flat=True)), order)
        self.assertEqual(self.client.post(url, {"order": f"{a.pk}"}).status_code, 400)
        self.client.post(reverse("dashboard:home_section_toggle", args=[a.pk]))
        self.assertIsNone(self.row(a))
        self.assertIsNotNone(self.row(b))

    def test_wrong_values_are_refused(self):
        section = self.section()
        for bad in ({"button_text": "Go", "button_url": "javascript:alert(1)"}, {"button_text": "Go", "button_url": ""},
                    {"background_colour": "red;}"}, {"text_colour": "url(x)"}, {"product_limit": "0"},
                    {"columns_desktop": "99"}, {"source": "category", "category": None}):
            r = self.send(section, heading="Gift ideas", **bad)
            self.assertEqual(r.status_code, 400, bad)
            self.assertTrue(r.json()["errors"], bad)
        self.assertFalse(HomeSection.objects.filter(heading="Gift ideas").exists())

    def test_original_rows_keep_their_texts_in_one_place(self):
        HomeSection.ensure_builtins()
        fav = HomeSection.objects.get(kind="favourites")
        self.assertEqual(self.document(fav)["content"]["home:favourites_title"], HomePage.load().favourites_title)
        old = HomeProductCard.objects.create(section="favourites", product=self.ring)
        self.send(fav, **{"home:favourites_title": "Loved most", "home:favourites_eyebrow": "Chosen", "home:favourites_text": "Try them.",
                          "home:favourites_button_text": "All rings", "home:favourites_button_url": "/shop/?x=1", "home:favourites_limit": "2"})
        home, fav = HomePage.load(), HomeSection.objects.get(pk=fav.pk)
        self.assertEqual((home.favourites_title, home.favourites_eyebrow, home.favourites_limit, home.favourites_button_url),
                         ("Loved most", "Chosen", 2, "/shop/?x=1"))
        self.assertEqual((fav.heading, fav.eyebrow, fav.button_url), ("", "", ""))
        self.assertTrue(HomeProductCard.objects.filter(pk=old.pk).exists())  # the same row, not a new one
        self.assertContains(self.shopper.get("/"), "Loved most")
        self.client.post(reverse("dashboard:home_section_delete", args=[fav.pk]))
        self.assertTrue(HomeSection.objects.filter(pk=fav.pk).exists())  # original sections are hidden, not deleted

    def test_only_staff(self):
        section = self.section()
        customer = Client()
        customer.force_login(User.objects.create_user("c@test.com", "c@test.com", "Pass-12345678"))
        one = [section.pk]
        gets = [reverse(f"dashboard:{n}") for n in ("home_sections", "home_section_add", "home_design", "home_preview", "home_media",
                                                    "home_section_products", "home_section_reviews", "home_design_preview")]
        gets += [reverse(f"dashboard:{n}", args=one) for n in ("home_section_edit", "home_section_preview")]
        posts = [reverse(f"dashboard:{n}") for n in ("home_section_order", "home_section_add", "home_media", "home_publish_all",
                                                     "home_design_draft", "home_design_preview")]
        posts += [reverse(f"dashboard:{n}", args=one) for n in ("home_section_draft", "home_section_preview", "home_section_toggle",
                                                                "home_section_duplicate", "home_section_delete")]
        posts.append(reverse("dashboard:product_colour_gallery", args=[self.ring.pk]))
        for urls, method in ((gets, "get"), (posts, "post")):
            for url in urls:
                self.assertEqual(getattr(customer, method)(url).status_code, 403, url)
                self.assertEqual(getattr(self.shopper, method)(url).status_code, 403, url)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.staff)
        for url in posts:
            self.assertEqual(strict.post(url).status_code, 403, url)


class ProductCardAdminTests(Base):
    def test_add_order_switch_off_and_remove_cards(self):
        section, second, third = self.section(), self.make_ring("Mira"), self.make_ring("Nova")
        self.send(section, cards=[self.ring, second, third])
        self.assertEqual([c["product"].name for c in self.row(section)], ["Luna", "Mira", "Nova"])
        rows = {c.product.name: c.pk for c in section.cards()}
        document = self.document(section)
        luna, mira, nova = document["items"]
        luna["values"]["row:is_active"] = False
        document["items"] = [nova, luna, mira]
        self.send(section, document=document)
        self.assertEqual([x["product"].name for x in self.row(section)], ["Nova", "Mira"])
        luna["values"]["row:is_active"] = True
        document["items"] = [nova, luna]
        self.send(section, document=document)
        self.assertEqual([x["product"].name for x in self.row(section)], ["Nova", "Luna"])
        self.assertEqual({c.pk for c in section.cards()}, {rows["Nova"], rows["Luna"]})  # the same rows as before
        self.assertTrue(Product.objects.filter(pk=second.pk).exists())
        self.send(section, product_limit="1")
        self.assertEqual([x["product"].name for x in self.row(section)], ["Nova"])

    def test_a_product_is_never_twice_in_a_section(self):
        section = self.section()
        r = self.send(section, cards=[self.ring, self.ring])
        self.assertEqual(r.status_code, 400)
        self.assertIn("already in the section", str(r.json()["errors"]))
        self.assertEqual(section.cards().count(), 0)
        HomeProductCard.objects.create(home_section=section, product=self.ring)
        with self.assertRaises(IntegrityError), transaction.atomic():
            HomeProductCard.objects.create(home_section=section, product=self.ring)
        with self.assertRaises(IntegrityError), transaction.atomic():
            HomeProductCard.objects.create(product=self.ring)  # belongs nowhere

    def test_cards_of_another_section_cannot_be_changed(self):
        mine, other = self.section(), self.section(heading="Other")
        card = HomeProductCard.objects.create(home_section=other, product=self.ring)
        document = self.document(mine)
        document["items"] = [{"key": str(card.pk), "values": {"row:product": self.ring.pk, "row:is_active": False}, "design": {}}]
        self.send(mine, document=document)
        card.refresh_from_db()
        self.assertTrue(card.is_active)
        self.assertEqual(card.home_section, other)

    def test_name_and_price_come_from_the_product(self):
        section = self.section()
        HomeProductCard.objects.create(home_section=section, product=self.ring)
        Product.objects.filter(pk=self.ring.pk).update(name="Luna Grande", regular_price=777)
        self.assertContains(self.shopper.get("/"), "Luna Grande")
        self.assertContains(self.shopper.get("/"), "£777")
        Product.objects.filter(pk=self.ring.pk).update(is_active=False)
        self.assertEqual(self.row(section), [])

    def test_sections_fill_themselves(self):
        made = self.make_ring("Mira")
        made.variations.update(stock_quantity=0, availability="made_to_order")
        Product.objects.filter(pk=made.pk).update(is_best_seller=True)
        Product.objects.filter(pk=self.ring.pk).update(is_new_arrival=True, is_featured=True)
        child = Category.objects.create(name="Bands", parent=self.category)
        Product.objects.filter(pk=made.pk).update(category=child)
        for source, names in {"best_sellers": ["Mira"], "new_arrivals": ["Luna"], "featured": ["Luna"],
                              "ready_to_ship": ["Luna"], "manual": []}.items():
            self.assertEqual([c["product"].name for c in self.row(self.section(source=source))], names, source)
        self.assertEqual(len(self.row(self.section(source="category", category=self.category))), 2)

    def test_product_picker(self):
        self.make_ring("Mira", is_active=False)
        url = reverse("dashboard:home_section_products")
        self.assertEqual([p["name"] for p in self.client.get(url).json()["products"]], ["Luna", "Mira"])
        found = self.client.get(url, {"q": "mir"}).json()["products"]
        self.assertEqual([(p["name"], p["visible"]) for p in found], [("Mira", False)])

    def test_each_part_of_the_card_can_be_switched_off(self):
        section = self.section()
        HomeProductCard.objects.create(home_section=section, product=self.ring)
        parts = {"show_title": 'class="hs-title"', "show_price": 'class="hs-price"', "show_wishlist": 'class="card-wish"',
                 "show_swatches": "data-colour=", "show_thumbs": "data-thumb="}
        html = self.shopper.get("/").content.decode()
        for part in parts.values():
            self.assertIn(part, html)
        for field, part in parts.items():
            HomeSection.objects.filter(pk=section.pk).update(**{field: False})
            self.assertNotIn(part, self.shopper.get("/").content.decode(), field)


class PreviewTests(Base):
    def test_unsaved_changes_are_shown_only_in_the_preview(self):
        section = self.section(is_visible=False)
        r = self.send(section, "preview", heading="Draft heading", button_text="Go", button_url="/shop/", cards=[self.ring])
        self.assertEqual(r.json()["errors"], {})
        for text in ("Draft heading", "Luna", "Go</a>", 'data-colour="rose-gold"', "data-thumb=", "£100", "card-media"):
            self.assertIn(text, r.json()["html"])
        self.assertIn("no-store", r["Cache-Control"])
        section.refresh_from_db()
        self.assertEqual(section.heading, "Best Sellers")
        self.assertEqual(section.cards().count(), 0)
        self.assertNotContains(self.shopper.get("/"), "Draft heading")
        preview = reverse("dashboard:home_section_preview", args=[section.pk])
        self.assertContains(self.client.get(preview), "Best Sellers")  # as saved, although hidden

    def test_original_row_and_mistakes(self):
        section = self.section()
        r = self.send(section, "preview", heading="Still shown", button_text="x", button_url="javascript:1").json()
        self.assertEqual(list(r["errors"]), ["content.section:button_url"])
        self.assertIn("Still shown", r["html"])
        self.assertNotIn("javascript:1", r["html"])
        HomeSection.ensure_builtins()
        fav = HomeSection.objects.get(kind="favourites")
        self.assertIn("Trial", self.send(fav, "preview", **{"home:favourites_title": "Trial"}).json()["html"])
        self.assertNotEqual(HomePage.load().favourites_title, "Trial")

    def test_every_kind_of_section_has_a_preview(self):
        HomeSection.ensure_builtins()
        for section in HomeSection.objects.all():
            self.assertEqual(self.client.get(reverse("dashboard:home_section_preview", args=[section.pk])).status_code, 200)


class ColourGalleryTests(Base):
    def url(self, product=None):
        return reverse("dashboard:product_colour_gallery", args=[(product or self.ring).pk])

    def send(self, action, colour="rose-gold", product=None, **data):
        return self.client.post(self.url(product), {"action": action, "colour": colour, **data})

    def rows(self, colour="Rose Gold"):
        return list(self.ring.images.filter(metal_colour__name=colour))

    def shown(self, colour="rose-gold"):
        """What customers see: on the card and on the product page."""
        HomeProductCard.objects.get_or_create(section="favourites", product=self.ring)
        card = [p["src"] for p in self.shopper.get("/").context["card_media"][str(self.ring.pk)][colour]]
        page = self.shopper.get(self.ring.get_absolute_url(), {"colour": colour})
        self.assertEqual(card, [p["src"] for p in page.context["initial_gallery"]])
        return card

    def test_panel_lists_every_colour(self):
        r = self.client.get(reverse("dashboard:product_edit", args=[self.ring.pk]))
        self.assertContains(r, "Variation images &amp; gallery")
        for slug in ("yellow-gold", "rose-gold", "white-gold", "all-colours"):
            self.assertContains(r, f'data-colour-gallery="{slug}"')
        self.assertContains(self.client.get(reverse("dashboard:product_add")), "Save the product with its metal colours first")

    def test_upload_order_main_replace_delete(self):
        first, second = self.rows()
        yellow = [i.pk for i in self.rows("Yellow Gold")]
        self.assertEqual(self.send("upload", photo=picture("new.jpg")).status_code, 200)
        third = self.rows()[2]
        self.send("order", order=f"p{third.pk},p{first.pk},p{second.pk}")
        self.assertEqual(self.rows(), [third, first, second])
        self.send("main", photo_id=f"p{second.pk}")
        self.assertEqual(self.rows(), [second, third, first])
        self.assertEqual(self.shown(), [i.image.url for i in self.rows()])
        old = third.image.name
        with self.captureOnCommitCallbacks(execute=True):
            answer = self.send("replace", photo_id=f"p{third.pk}", photo=picture("better.png", fmt="PNG")).json()
        third.refresh_from_db()
        self.assertIn("better", third.image.name)
        self.assertFalse(default_storage.exists(old))
        self.assertEqual(self.rows(), [second, third, first])
        self.assertIn(third.image.url, [i["src"] for i in answer["images"]])
        with self.captureOnCommitCallbacks(execute=True):
            self.send("delete", photo_id=f"p{first.pk}")
        self.assertFalse(default_storage.exists(first.image.name))
        self.assertEqual(self.rows(), [second, third])
        self.send("upload", photo=picture("main.webp", fmt="WEBP"), main="1")
        self.assertIn("main", self.rows()[0].image.name)
        self.assertEqual([i.pk for i in self.rows("Yellow Gold")], yellow)  # other colours are untouched

    def test_a_photo_of_another_colour_or_product_is_refused(self):
        yellow, other = self.rows("Yellow Gold")[0], self.make_ring("Mira").images.first()
        for photo in (yellow, other):
            for action in ("delete", "main"):
                self.assertEqual(self.send(action, photo_id=f"p{photo.pk}").status_code, 404)
        self.assertEqual(self.send("order", order=f"p{yellow.pk}").status_code, 409)
        self.assertEqual(self.send("upload", colour="blue", photo=picture()).status_code, 404)
        self.assertEqual(ProductImage.objects.count(), 12)

    @override_settings(MAX_IMAGE_UPLOAD_SIZE=1024 * 1024)
    def test_only_real_pictures_of_a_reasonable_size(self):
        big = picture("big.jpg")
        big.write(b"0" * 1024 * 1024 * 2)
        big.size = 1024 * 1024 * 2
        for bad in (SimpleUploadedFile("x.jpg", b"<script>alert(1)</script>"), SimpleUploadedFile("x.svg", b"<svg/>"),
                    picture("x.bmp", fmt="BMP"), big):
            r = self.send("upload", photo=bad)
            self.assertEqual(r.status_code, 400, bad.name)
            self.assertTrue(r.json()["error"])
        self.assertEqual(len(self.rows()), 2)

    def test_a_variations_own_photos_join_the_gallery_without_losing_a_file(self):
        rose = self.ring.variations.get(sku="LUNA-R")
        rose.image = picture("own.jpg")
        rose.save()
        extra = VariationImage.objects.create(variation=rose, image=picture("own-extra.jpg"))
        before = self.shown()
        self.assertEqual(before, [rose.image.url, extra.image.url])  # own photos are shown instead of the gallery
        page = self.client.get(reverse("dashboard:product_edit", args=[self.ring.pk])).content.decode()
        self.assertIn(f'data-photo="v{rose.pk}"', page)
        self.assertIn(f'data-photo="g{extra.pk}"', page)
        with self.captureOnCommitCallbacks(execute=True):
            answer = self.send("main", photo_id=f"g{extra.pk}").json()
        self.assertEqual(answer["joined"], [f"v{rose.pk}", f"g{extra.pk}"])
        self.assertEqual(self.shown()[:2], before[::-1])
        for file in (rose.image, extra.image):
            self.assertTrue(default_storage.exists(file.name))
        rose.refresh_from_db()
        self.assertFalse(rose.image)
        self.assertEqual(rose.main_photo.url, extra.image.url)  # the bag still shows a rose photo

    def test_featured_photo_follows_the_main_photo_of_its_colour(self):
        first, second = self.rows("Yellow Gold")
        first.is_featured = True
        first.save()
        self.send("main", colour="yellow-gold", photo_id=f"p{second.pk}")
        self.assertEqual(self.rows("Yellow Gold")[0], second)
        self.assertEqual(list(self.ring.images.filter(is_featured=True)), [second])

    def test_a_new_colour_gets_its_own_gallery(self):
        platinum = AttributeValue.objects.create(attribute=self.metal, value="Platinum", colour="#E5E4E2", sort_order=9)
        var = ProductVariation.objects.create(product=self.ring, sku="LUNA-P", regular_price=300, stock_quantity=1, sort_order=9)
        var.attribute_values.add(platinum)
        self.assertEqual(self.shown("platinum"), [])  # no photo yet: never another colour's
        self.send("upload", colour="platinum", photo=picture("plat.jpg"))
        self.assertEqual(MetalColour.objects.get(name="Platinum").hex_code, "#E5E4E2")
        self.assertEqual(len(self.shown("platinum")), 1)
        self.send("upload", colour="all-colours", photo=picture("box.jpg"))
        self.assertEqual(len(self.shown("platinum")), 2)

    def test_simple_products(self):
        band = Product.objects.create(name="Band", sku="BAND", category=self.category, regular_price=50, made_to_order=True)
        band.metal_colours.set(MetalColour.objects.filter(name__in=["Yellow Gold", "Rose Gold"]))
        self.send("upload", product=band, photo=picture("band.jpg"))
        self.assertEqual(band.images.get().metal_colour.name, "Rose Gold")


class CardAndProductPageTests(Base):
    def test_card_has_every_photo_of_each_colour_and_no_other(self):
        section = self.section()
        HomeProductCard.objects.create(home_section=section, product=self.ring)
        page = self.shopper.get("/")
        media = json.loads(page.content.decode().split('id="card-media" type="application/json">')[1].split("</script>")[0])
        colours = media[str(self.ring.pk)]
        self.assertEqual(set(colours), {"yellow-gold", "rose-gold", "white-gold"})
        for name in self.golds:
            self.assertEqual([p["src"] for p in colours[name.lower().replace(" ", "-")]],
                             [i.image.url for i in self.ring.images.filter(metal_colour__name=name)])
        card = self.row(section)[0]
        self.assertEqual((card["selected"], len(card["thumbs"])), ("yellow-gold", 2))

    def test_the_selected_dot_matches_the_photo_shown(self):
        section = self.section()
        rose = self.ring.images.filter(metal_colour__name="Rose Gold").first()
        rose.is_featured = True
        rose.save()
        HomeProductCard.objects.create(home_section=section, product=self.ring)
        card = self.row(section)[0]
        self.assertEqual(card["selected"], "rose-gold")
        self.assertEqual(card["url"], self.ring.get_absolute_url() + "?colour=rose-gold")
        self.assertEqual(card["thumbs"][0]["src"], rose.image.url)

    def test_the_same_product_in_two_sections(self):
        a, b = self.section(), self.section(heading="B")
        for s in (a, b):
            HomeProductCard.objects.create(home_section=s, product=self.ring)
        html = self.shopper.get("/").content.decode()
        self.assertEqual(html.count(f'data-product="{self.ring.pk}"'), 2)
        self.assertEqual(html.count('id="card-media"'), 1)

    def test_more_cards_do_not_mean_more_queries(self):
        section = self.section()
        HomeProductCard.objects.create(home_section=section, product=self.ring)
        self.shopper.get("/")
        with self.assertNumQueries(self.count_queries()):
            pass_through = self.shopper.get("/")
        self.assertEqual(pass_through.status_code, 200)
        one = self.count_queries()
        for name in ("Mira", "Nova", "Orla"):
            HomeProductCard.objects.create(home_section=section, product=self.make_ring(name))
        self.assertEqual(self.count_queries(), one)

    def count_queries(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as queries:
            self.shopper.get("/")
        return len(queries)

    def test_product_page_opens_in_the_chosen_colour(self):
        for name, value in self.golds.items():
            slug = name.lower().replace(" ", "-")
            page = self.shopper.get(self.ring.get_absolute_url(), {"colour": slug})
            self.assertEqual(page.context["preselected"], {value.pk})
            self.assertEqual([p["src"] for p in page.context["initial_gallery"]],
                             [i.image.url for i in self.ring.images.filter(metal_colour__name=name)])
            data = next(v for v in page.context["variation_data"] if v["values"] == [value.pk])
            var = self.ring.variations.get(attribute_values=value)
            self.assertEqual((data["sku"], data["amount"], data["stock"]),
                             (var.sku, float(var.regular_price), var.stock_quantity))
        for odd in ("nonsense", "<script>alert(1)</script>"):
            page = self.shopper.get(self.ring.get_absolute_url(), {"colour": odd})
            self.assertEqual(page.context["preselected"], {self.golds["Yellow Gold"].pk})
            self.assertNotContains(page, "alert(1)")

    def test_the_chosen_variation_goes_into_the_bag(self):
        rose = self.ring.variations.get(sku="LUNA-R")
        self.shopper.post(reverse("cart:add", args=[self.ring.pk]), {"variation": rose.pk, "quantity": 1})
        line = self.shopper.get(reverse("cart:detail")).context["cart"].lines[0]
        self.assertEqual((line.variation, line.unit_price), (rose, rose.regular_price))
        self.assertEqual(line.image.name, self.ring.images.filter(metal_colour__name="Rose Gold").first().image.name)
        self.shopper.post(reverse("cart:add", args=[self.ring.pk]), {"variation": rose.pk, "quantity": 5})  # 2 in stock
        self.assertEqual(self.shopper.get(reverse("cart:detail")).context["cart"].lines[0].quantity, 1)

    def test_simple_product_opens_and_sells_in_the_chosen_colour(self):
        band = Product.objects.create(name="Band", sku="BAND", category=self.category, regular_price=50, made_to_order=True)
        band.metal_colours.set(MetalColour.objects.filter(name="Yellow Gold"))
        rose = MetalColour.objects.get(name="Rose Gold")
        ProductImage.objects.create(product=band, metal_colour=rose, image=picture("band.jpg"))  # offered by its photo
        page = self.shopper.get(band.get_absolute_url(), {"colour": "rose-gold"})
        self.assertEqual(page.context["selected_colour"], rose)
        self.shopper.post(reverse("cart:add", args=[band.pk]), {"colour": rose.pk, "quantity": 1})
        self.assertEqual(self.shopper.get(reverse("cart:detail")).context["cart"].lines[0].colour, rose)
