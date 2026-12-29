"""The homepage editor: every type of section, design, pictures, drafts, publishing, earlier versions and safety."""
import copy
import io
import json
import re

from django.contrib.auth.models import Permission
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase
from django.urls import reverse
from PIL import Image, ImageDraw

from apps.orders.models import Order
from apps.products.models import Product, Review
from apps.website.homepage import documents, media, schema
from apps.website.homepage.custom_css import CssError, scoped
from apps.website.homepage.styles import css_of_section
from apps.website.media_files import delete_file, referenced_media_names
from apps.website.models import FAQ, ContentCard, HomeDraft, HomePage, HomeRevision, HomeSection, MediaAsset

from .test_homepage_management import Base, picture

GIF = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"


def large_picture(width=2000, height=1200):
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (120, 90, 60)).save(buf, "JPEG")
    return SimpleUploadedFile("large.jpg", buf.getvalue())


class EditorBase(Base):
    def setUp(self):
        super().setUp()
        HomeSection.ensure_builtins()
        self.staff.user_permissions.add(Permission.objects.get(codename="change_customstyle"))

    def builtin(self, kind):
        return HomeSection.objects.get(kind=kind)

    def added(self, kind):
        self.client.post(reverse("dashboard:home_section_add"), {"kind": kind})
        return HomeSection.objects.filter(kind=kind).latest("pk")

    def home(self):
        return self.shopper.get("/").content.decode()

    def upload(self, file=None):
        r = self.client.post(reverse("dashboard:home_media"), {"file": file or picture()})
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()["picture"]


class PublishingTests(EditorBase):
    def test_draft_preview_publish(self):
        """The heading of the hero: draft → preview → publish. Customers see only the last step."""
        hero = self.builtin("hero")
        self.assertEqual(self.send(hero, "save", **{"home:hero_heading": "A new beginning"}).json(), {"ok": True, "draft": True})
        self.assertNotIn("A new beginning", self.home())
        self.assertContains(self.client.get(reverse("dashboard:home_preview")), "A new beginning")
        self.assertContains(self.client.get(reverse("dashboard:home_section_preview", args=[hero.pk])), "A new beginning")
        self.assertContains(self.client.get(reverse("dashboard:home_sections")), "1 draft")
        self.assertEqual(self.document(hero)["content"]["home:hero_heading"], "A new beginning")  # kept for the next visit
        self.assertTrue(self.send(hero).json().get("ok"))
        self.assertIn("A new beginning", self.home())
        self.assertFalse(HomeDraft.objects.exists())

    def test_discard_and_unchanged(self):
        hero = self.builtin("hero")
        before = HomePage.load().hero_heading
        self.send(hero, "save", **{"home:hero_heading": "Not this"})
        self.send(hero, "discard")
        self.assertEqual(self.document(hero)["content"]["home:hero_heading"], before)
        self.assertEqual(self.send(hero, "save").json(), {"ok": True, "draft": False})  # the same as live: no draft

    def test_restore_an_earlier_version(self):
        hero = self.builtin("hero")
        original = HomePage.load().hero_heading
        self.send(hero, **{"home:hero_heading": "Second"})
        self.send(hero, **{"home:hero_heading": "Third"})
        versions = list(HomeRevision.objects.filter(section=hero))
        self.assertEqual([v.data["content"]["home:hero_heading"] for v in versions], ["Third", "Second", original])
        shown = self.client.get(reverse("dashboard:home_section_edit", args=[hero.pk])).context["editor"]["versions"]
        self.assertEqual([v["live"] for v in shown], [True, False, False])
        url = reverse("dashboard:home_section_draft", args=[hero.pk])
        r = self.client.post(url, {"action": "restore", "revision": versions[2].pk}, content_type="application/json")
        self.assertTrue(r.json().get("ok"))
        self.assertIn("Third", self.home())  # restoring only makes a draft
        self.send(hero)
        self.assertEqual(HomePage.load().hero_heading, original)
        other = self.builtin("about")
        r = self.client.post(reverse("dashboard:home_section_draft", args=[other.pk]),
                             {"action": "restore", "revision": versions[0].pk}, content_type="application/json")
        self.assertEqual(r.status_code, 404)  # the version of another section

    def test_history_has_a_limit(self):
        hero = self.builtin("hero")
        for n in range(HomeRevision.KEEP + 3):
            documents.publish(hero, {**documents.live_document(hero), "design": {"heading": {"radius": n}}}, self.staff)
        self.assertEqual(HomeRevision.objects.filter(section=hero).count(), HomeRevision.KEEP)

    def test_changes_made_elsewhere_are_not_overwritten_silently(self):
        hero = self.builtin("hero")
        self.send(hero, "save", **{"home:hero_heading": "Mine"})
        HomePage.objects.update(hero_text="Changed under Homepage settings")
        r = self.send(hero)
        self.assertEqual((r.status_code, r.json()["stale"]), (409, True))
        self.assertIn("Changed under Homepage settings", self.home())
        document = self.document(hero)
        r = self.client.post(reverse("dashboard:home_section_draft", args=[hero.pk]),
                             {"action": "publish", "document": document, "force": True}, content_type="application/json")
        self.assertTrue(r.json().get("ok"))
        self.assertIn("Mine", self.home())
        self.assertTrue(any("Changed under" in v.data["content"]["home:hero_text"] for v in HomeRevision.objects.filter(section=hero)))

    def test_publish_all_together_or_nothing(self):
        hero, about = self.builtin("hero"), self.builtin("about")
        self.send(hero, "save", **{"home:hero_heading": "All one"})
        self.send(about, "save", **{"home:about_title": "All two"})
        draft = HomeDraft.objects.get(section=about)
        good = copy.deepcopy(draft.data)
        draft.data["content"]["section:background_colour"] = "wrong"
        draft.save()
        self.client.post(reverse("dashboard:home_publish_all"))
        self.assertNotIn("All one", self.home())
        self.assertEqual(HomeDraft.objects.count(), 2)
        HomeDraft.objects.filter(section=about).update(data=good)
        self.client.post(reverse("dashboard:home_publish_all"))
        self.assertIn("All one", self.home())
        self.assertIn("All two", self.home())
        self.assertFalse(HomeDraft.objects.exists())

    def test_incomplete_requests_change_nothing(self):
        hero = self.builtin("hero")
        url = reverse("dashboard:home_section_draft", args=[hero.pk])
        for body in ({}, {"action": "publish"}, {"action": "publish", "document": []}, {"action": "delete", "document": {}}):
            self.assertEqual(self.client.post(url, body, content_type="application/json").status_code, 400, body)
        self.assertEqual(self.client.post(url, "{broken", content_type="application/json").status_code, 400)
        self.assertFalse(HomeRevision.objects.exists())


class SectionTests(EditorBase):
    def test_every_type_opens_previews_publishes_and_stays_the_same(self):
        for kind in schema.ADDABLE:
            self.added(kind)
        HomeSection.ensure_parts()
        self.assertEqual({k for k in schema.KINDS if k != "global"}, set(HomeSection.objects.values_list("kind", flat=True)))
        for section in HomeSection.objects.all():
            with self.subTest(kind=section.kind):
                document = self.document(section)
                self.assertEqual(self.send(section, "preview").json()["errors"], {})
                self.assertEqual(self.send(section).status_code, 200)
                section.refresh_from_db()
                self.assertFalse(section.is_draft)
                live = documents.live_document(section)
                self.assertEqual((live["content"], live["design"]), (document["content"], document["design"]))
                self.assertEqual([i["values"] for i in live["items"]], [i["values"] for i in document["items"]])
        self.assertEqual(self.shopper.get("/").status_code, 200)

    def test_every_field_of_every_type_is_saved(self):
        """Fill each field with a new value, publish, and read it back from the live version."""
        name = self.upload()["name"]
        values = {"textarea": "New text", "image": name, "colour": "#AB12CD", "bool": None, "url": "/shop/?new=1", "icon": "fa-solid fa-gem",
                  "slug": "place", "classes": "my-class", "css": "h2 { color: red; }", "category": self.category.pk}
        for kind in schema.ADDABLE:
            self.added(kind)
        for section in HomeSection.objects.all():
            document, expected = self.document(section), {}
            for field in schema.content_fields(section.kind):
                old = document["content"][field.store]
                if field.type == "bool":
                    new = not old
                elif field.type == "select":
                    new = next(str(c[0]) for c in field.choices if str(c[0]) not in ("", str(old)))
                elif field.type == "number":
                    new = field.min + 1 if old != field.min + 1 else field.min + 2
                elif field.type == "slug":
                    new = f"place-{section.pk}"
                else:
                    new = values.get(field.type, "New words")
                expected[field.store] = new
            document["content"].update(expected)
            with self.subTest(kind=section.kind):
                r = self.send(section, document=document)
                self.assertEqual(r.status_code, 200, r.content)
                live = documents.live_document(HomeSection.objects.get(pk=section.pk))["content"]
                self.assertEqual({k: str(v) for k, v in live.items()}, {k: str(v) for k, v in expected.items()})
        self.assertEqual(self.shopper.get("/").status_code, 200)

    def test_cards_can_be_added_changed_ordered_hidden_and_deleted(self):
        begin = self.builtin("begin")
        ContentCard.objects.filter(section="begin").delete()
        kept = ContentCard.objects.create(section="begin", title="Kept", sort_order=1)
        gone = ContentCard.objects.create(section="begin", title="Gone", sort_order=2)
        document = self.document(begin)
        new = documents.blank_item("begin")
        new["values"].update({"row:title": "Fresh card", "row:url": "/shop/"})
        new["design"] = {"card": {"bg": "#ABCDEF"}}
        document["items"] = [new, document["items"][0]]
        self.assertTrue(self.send(begin, document=document).json().get("ok"))
        self.assertEqual(list(ContentCard.objects.filter(section="begin").order_by("sort_order").values_list("title", flat=True)), ["Fresh card", "Kept"])
        self.assertTrue(ContentCard.objects.filter(pk=kept.pk).exists())
        self.assertFalse(ContentCard.objects.filter(pk=gone.pk).exists())
        html = self.home()
        self.assertLess(html.index("Fresh card"), html.index("Kept"))
        self.assertIn("#ABCDEF", html)  # the design of this card only
        document = self.document(begin)
        document["items"][0]["values"]["row:is_active"] = False
        self.send(begin, document=document)
        self.assertNotIn("Fresh card", self.home())

    def test_questions_are_the_real_ones(self):
        FAQ.objects.all().delete()
        FAQ.objects.create(question="Old question?", answer="Yes.")
        faq = self.builtin("faq")
        document = self.document(faq)
        new = documents.blank_item("faq")
        new["values"].update({"row:question": "New question?", "row:answer": "No."})
        document["items"].append(new)
        document["items"][0]["values"]["row:is_active"] = False
        self.send(faq, document=document)
        self.assertIn("New question?", self.home())
        self.assertNotIn("Old question?", self.home())
        self.assertContains(self.shopper.get(reverse("faqs")), "New question?")

    def test_testimonials_show_only_approved_reviews_unchanged(self):
        good = Review.objects.create(product=self.ring, name="A", rating=5, title="Lovely", body="As it is.", status="approved")
        waiting = Review.objects.create(product=self.ring, name="B", rating=1, title="Waiting", body="Not yet.", status="pending")
        section = self.added("custom_testimonials")
        document = self.document(section)

        def item(review):
            blank = documents.blank_item("custom_testimonials")
            blank["values"]["row:review"] = review.pk
            return blank
        document["items"] = [item(waiting)]
        self.assertEqual(self.send(section, document=document).status_code, 400)
        document["items"] = [item(good)]
        self.assertEqual(self.send(section, document=document).status_code, 200)
        self.assertIn("As it is.", self.home())
        Review.objects.filter(pk=good.pk).update(status="rejected")
        self.assertNotIn("As it is.", self.home())
        picker = self.client.get(reverse("dashboard:home_section_reviews")).json()["products"]
        self.assertEqual(picker, [])
        good.refresh_from_db()
        self.assertEqual((good.body, good.rating), ("As it is.", 5))

    def test_added_sections_are_drafts_and_can_be_copied_and_deleted(self):
        section = self.added("custom_text")
        self.assertTrue(section.is_draft)
        self.send(section, heading="Only once")
        self.client.post(reverse("dashboard:home_section_duplicate", args=[section.pk]))
        copied = HomeSection.objects.latest("pk")
        self.assertEqual(self.home().count("Only once"), 1)  # the copy is not published
        self.send(copied, heading="The copy")
        html = self.home()
        self.assertLess(html.index("Only once"), html.index("The copy"))
        self.client.post(reverse("dashboard:home_section_delete", args=[section.pk]))
        self.assertNotIn("Only once", self.home())
        self.client.post(reverse("dashboard:home_section_duplicate", args=[self.builtin("hero").pk]))
        self.assertEqual(HomeSection.objects.filter(kind="hero").count(), 1)

    def test_design_of_each_device_and_the_whole_page(self):
        about = self.builtin("about")
        self.send(about, design={"heading": {"size": {"d": 51, "m": 23}, "colour": "#123456"},
                                 "section": {"pad_top": {"t": 77}, "animation": "up", "hide_m": True}})
        html = self.home()
        css = re.search(rf"<style>(\.hs-{about.pk}.*?)</style>", html, re.S) or re.search(rf"<style>([^<]*\.hs-{about.pk}[^<]*)</style>", html)
        css = css.group(1)
        for text in ("51px", "23px", "#123456", "77px", "@media"):
            self.assertIn(text, css)
        self.assertLess(css.index("@media"), css.index("23px"))
        self.assertIn('data-animate="up"', html)
        r = self.send(None, design={"headings": {"colour": "#654321"}})
        self.assertTrue(r.json().get("ok"))
        self.assertIn("#654321", self.home())

    def test_the_shop_is_untouched(self):
        products, orders = Product.objects.count(), Order.objects.count()
        for section in HomeSection.objects.all():
            self.send(section, background_colour="#FAFAFA")
        self.assertEqual((Product.objects.count(), Order.objects.count()), (products, orders))
        for url in (reverse("products:shop"), self.ring.get_absolute_url(), reverse("cart:detail")):
            self.assertEqual(self.shopper.get(url).status_code, 200, url)


class IndependenceTests(EditorBase):
    """Every banner, picture, heading, text and button has a design of its own."""

    def setUp(self):
        super().setUp()
        ContentCard.objects.filter(section="promo").delete()
        self.one, self.two = (ContentCard.objects.create(
            section="promo", title=f"Banner {n}", text="Text", button_text="Go", url="/shop/", image=picture(f"b{n}.jpg"), sort_order=n) for n in (1, 2))
        self.promo = self.builtin("promo")

    def rules(self, card, html=None):
        """The CSS rules that reach this banner: {what is behind its selector: declarations}."""
        out = {}
        for selector, css in re.findall(rf'\[data-item="{card.pk}"\]([^{{,]*)\{{([^}}]*)\}}', html or self.home()):
            out.setdefault(selector.strip(), []).append(css)
        return out

    def change(self, card, element, values, action="publish"):
        document = self.document(self.promo)
        item = next(i for i in document["items"] if i["key"] == str(card.pk))
        item["design"].setdefault(element, {}).update(values)
        r = self.send(self.promo, action, document=document)
        self.assertTrue(r.json().get("ok") or r.json().get("html"), r.content)
        return r

    def test_a_change_of_one_banner_never_reaches_the_other(self):
        for element, values, expected in (
                ("image", {"bg": "#000000"}, "background-color:#000000"), ("title", {"size": {"d": 52}}, "font-size:52px"),
                ("button", {"bg": "#AA2200"}, "background:#AA2200"), ("image", {"height": {"d": 260}, "width": {"d": 60}}, "height:260px"),
                ("text", {"colour": "#00AA00", "mt": {"m": 9}}, "color:#00AA00"), ("card", {"bg": "#EEEEEE", "pt": {"d": 12}, "shadow": "soft"}, "#EEEEEE")):
            with self.subTest(element=element):
                before = self.rules(self.two)
                self.change(self.one, element, values)
                self.assertIn(expected, str(self.rules(self.one)))
                self.assertEqual(self.rules(self.two), before)
                self.two.refresh_from_db()
                self.assertEqual(self.two.design, {})
        self.change(self.two, "button", {"bg": "#0000AA"})  # and the other way round
        self.assertIn("background:#AA2200", str(self.rules(self.one)))
        self.assertNotIn("#0000AA", str(self.rules(self.one)))

    def test_one_screen_does_not_change_the_others(self):
        self.change(self.one, "title", {"size": {"m": 19}})
        html = self.home()
        before = html[:html.index("font-size:19px")]
        self.assertEqual(before[before.rindex("@media"):].split("{")[0].replace(" ", ""), "@media(max-width:600px)")
        self.assertEqual(html.count("font-size:19px"), 1)

    def test_draft_publish_and_restore_keep_each_banner_apart(self):
        self.change(self.one, "image", {"bg": "#000000"}, "save")
        self.assertNotIn("#000000", str(self.rules(self.one)))  # customers: not yet
        saved = {i["key"]: i["design"] for i in self.document(self.promo)["items"]}  # a new visit of the editor
        self.assertEqual(saved, {str(self.one.pk): {"image": {"bg": "#000000"}}, str(self.two.pk): {}})
        self.change(self.two, "title", {"colour": "#112233"})
        self.assertIn("#000000", str(self.rules(self.one)))
        self.assertIn("#112233", str(self.rules(self.two)))
        first = HomeRevision.objects.filter(section=self.promo).last()
        self.client.post(reverse("dashboard:home_section_draft", args=[self.promo.pk]), {"action": "restore", "revision": first.pk}, content_type="application/json")
        self.send(self.promo)
        self.assertEqual((self.rules(self.one), self.rules(self.two)), ({}, {}))

    def test_publishing_a_section_leaves_other_sections_and_drafts_alone(self):
        hero, about = self.builtin("hero"), documents.live_document(self.builtin("about"))
        self.send(hero, "save", **{"home:hero_heading": "Not finished"})
        self.change(self.one, "title", {"size": {"d": 40}})
        self.assertEqual(self.document(hero)["content"]["home:hero_heading"], "Not finished")
        self.assertNotIn("Not finished", self.home())
        self.assertEqual(documents.live_document(self.builtin("about")), about)

    def test_a_shared_design_of_before_is_handed_out(self):
        """“Design of all banners” no longer exists: each banner gets a copy, and what it had of its own wins."""
        HomeSection.objects.filter(pk=self.promo.pk).update(design={
            "items_title": {"size": {"d": 44, "m": 22}, "colour": "#111111"}, "section": {"pad_top": {"d": 5}}})
        ContentCard.objects.filter(pk=self.two.pk).update(design={"title": {"size": {"d": 60}}})
        html = self.home()  # not published again yet: looks as before
        self.assertIn("font-size:44px", html)
        document = self.document(self.promo)
        self.assertEqual(document["design"], {"section": {"pad_top": {"d": 5}}})
        self.assertEqual([i["design"] for i in document["items"]], [
            {"title": {"size": {"d": 44, "m": 22}, "colour": "#111111"}}, {"title": {"size": {"d": 60, "m": 22}, "colour": "#111111"}}])
        self.assertEqual(self.send(self.promo, "save").json(), {"ok": True, "draft": False})  # nothing was changed by that
        self.change(self.one, "title", {"colour": "#999999"})
        self.assertIn("color:#111111", str(self.rules(self.two)))
        self.promo.refresh_from_db()
        self.assertEqual(self.promo.design, {"section": {"pad_top": {"d": 5}}})

    def test_the_position_of_two_buttons_moves_to_their_row(self):
        hero = self.builtin("hero")
        HomeSection.objects.filter(pk=hero.pk).update(design={"button1": {"align": {"d": "center"}, "bg": "#123123"}})
        self.assertIn("justify-content:center", self.home())
        self.assertEqual(self.document(hero)["design"], {"button1": {"bg": "#123123"}, "buttons": {"align": {"d": "center"}}})

    def test_every_rule_of_an_item_names_that_item(self):
        """All controls of all elements of every type: no rule of an item's design can reach anything else."""
        for kind in schema.ADDABLE:
            self.added(kind)
        fixed = {"colour": "#12AB34", "focus": [10, 20], "bool": True, "image": "x.jpg"}

        def value(control):
            one = fixed.get(control["type"]) or (control["choices"][0][0] if control["type"] == "select" else control["max"])
            return dict.fromkeys("dtm", one) if control["dev"] else one
        for kind in schema.KINDS:
            for name, spec in schema.collections(kind).items():
                class Item:
                    item_key, design = "KEY", {e.key: {c["name"]: value(c) for c in schema.STYLE[e.style]} for e in spec.elements}
                section = HomeSection(pk=7, kind=kind)
                css = css_of_section(section, **{name: [Item]})
                self.assertGreater(css.count("{"), 20, kind)
                for selector in re.findall(r"([^{}@]+)\{[^{}]*\}", css):
                    for part in re.split(r",(?![^(]*\))", selector):
                        self.assertIn('[data-item="KEY"]', part, (kind, selector))

    def test_every_element_of_a_section_has_its_own_place(self):
        for kind in schema.KINDS:
            keys = [e.key for e in schema.elements_of(kind)]
            self.assertEqual(len(keys), len(set(keys)), kind)
            for spec in schema.collections(kind).values():
                keys = [e.key for e in spec.elements]
                self.assertEqual(len(keys), len(set(keys)), kind)
                self.assertLessEqual(set(spec.order), set(keys), kind)
            self.assertLessEqual(set(schema.KINDS[kind].order), {e.key for e in schema.KINDS[kind].elements}, kind)

    def test_order_of_elements(self):
        document = self.document(self.promo)
        document["items"][0]["design"] = {"order": ["title", "image", "evil"]}
        self.send(self.promo, document=document)
        html = self.home()
        html = html[html.index('class="bg-section"'):]
        self.assertLess(html.index("<h1>Banner 1"), html.index("<img"))
        rest = html[html.index("Go</button>"):]
        self.assertLess(rest.index("<img"), rest.index("<h1>Banner 2"))
        self.assertEqual([i["design"] for i in self.document(self.promo)["items"]], [{"order": ["title", "image", "text", "button"]}, {}])
        hero = self.builtin("hero")
        self.send(hero, design={"order": ["text", "eyebrow", "heading", "heading2", "buttons"]})
        html, home = self.home(), HomePage.load()
        self.assertLess(html.index(f"<span>{home.hero_text[:20]}"), html.index(f"<p>{home.hero_eyebrow[:10]}"))

    def test_elements_can_be_added_to_any_section(self):
        document = self.document(self.promo)
        block = documents.blank_item("promo", "blocks")
        block["values"].update({"row:type": "heading", "row:title": "Extra <b>heading</b>", "extras:place": "above"})
        block["design"] = {"title": {"size": {"d": 61}}}
        document["blocks"] = [block]
        self.send(self.promo, document=document)
        html = self.home()
        self.assertIn("Extra &lt;b&gt;heading", html)
        self.assertLess(html.index("Extra &lt;b"), html.index('class="bg-section"'))
        self.assertIn("font-size:61px", html)
        document = self.document(self.promo)
        self.assertEqual(len(document["blocks"]), 1)
        document["blocks"][0]["values"].update({"row:type": "button", "row:button_text": "x", "row:url": "javascript:alert(1)"})
        self.assertEqual(self.send(self.promo, document=document).status_code, 400)
        document["blocks"] = []
        self.send(self.promo, document=document)
        self.assertNotIn("Extra &lt;b", self.home())

    def test_a_background_picture_is_checked_and_kept(self):
        name = self.upload(picture("back.jpg", (7, 7, 7)))["name"]
        for wrong in ("../x.jpg", "x');}*{display:none", 5, ["a"]):
            document = self.document(self.promo)
            document["items"][0]["design"] = {"card": {"bg_image": wrong}}
            self.assertEqual(self.send(self.promo, document=document).status_code, 400, wrong)
        self.change(self.one, "card", {"bg_image": name})
        self.assertIn(default_storage.url(name), str(self.rules(self.one)))
        self.assertEqual(self.client.post(reverse("dashboard:home_media"), {"delete": MediaAsset.objects.get(file=name).pk}).status_code, 409)

    def test_the_editor_switches_sections_without_a_new_page(self):
        r = self.client.get(reverse("dashboard:home_section_edit", args=[self.promo.pk]), headers={"accept": "application/json"})
        data = r.json()
        self.assertEqual((data["kind"], len(data["document"]["items"])), ("promo", 2))
        self.assertEqual([e["key"] for e in data["collections"]["items"]["elements"]], ["card", "image", "title", "text", "button"])
        self.assertEqual(len(data["sections"]), HomeSection.on_page.count())
        self.assertEqual([p["title"] for p in data["parts"]], ["Header", "Footer"])
        self.assertEqual(self.shopper.get(reverse("dashboard:home_section_edit", args=[self.promo.pk]), headers={"accept": "application/json"}).status_code, 403)


class PictureTests(EditorBase):
    def test_white_background_can_be_removed(self):
        art = Image.new("RGB", (300, 200), "white")
        ImageDraw.Draw(art).ellipse((80, 30, 220, 170), fill=(90, 90, 90))
        ImageDraw.Draw(art).ellipse((130, 80, 170, 120), fill="white")  # white inside the object stays
        buf = io.BytesIO()
        art.save(buf, "PNG")
        info = self.upload(SimpleUploadedFile("ring.png", buf.getvalue()))
        url = reverse("dashboard:home_media")
        new = self.client.post(url, {"cutout": info["name"]}).json()["picture"]
        self.assertNotEqual(new["name"], info["name"])
        self.assertTrue(default_storage.exists(info["name"]))
        with default_storage.open(new["name"]) as file:
            result = Image.open(file).convert("RGBA")
            self.assertEqual([result.getpixel(xy)[3] for xy in ((3, 3), (100, 100), (150, 100))], [0, 255, 255])
        self.assertEqual(self.client.post(url, {"cutout": self.upload()["name"]}).status_code, 400)  # no white around it
        self.assertEqual(self.client.post(url, {"cutout": "../../etc/passwd"}).status_code, 400)

    def test_upload_use_and_replace(self):
        info = self.upload(large_picture())
        asset = MediaAsset.objects.get(pk=info["id"])
        self.assertEqual((asset.width, asset.height), (2000, 1200))
        self.assertTrue(all(default_storage.exists(n) for n in [asset.file.name, *asset.variants.values()]))
        hero = self.builtin("hero")
        self.send(hero, **{"home:hero_image": asset.file.name})
        self.assertIn(asset.file.name.rsplit("/", 1)[-1].split(".")[0], self.home())
        about = self.builtin("about")
        self.send(about, **{"home:about_image": asset.file.name, "extras:image_alt": "Our workshop"})
        html = self.home()
        self.assertIn("srcset=", html)
        self.assertIn('alt="Our workshop"', html)
        self.assertNotIn("data:image/jpeg", html)

    def test_pictures_in_use_are_not_deleted(self):
        info, spare = self.upload(), self.upload(picture("other.jpg", (1, 2, 3)))
        url = reverse("dashboard:home_media")
        about = self.builtin("about")
        self.send(about, "save", **{"home:about_image": info["name"]})  # only in a draft
        r = self.client.post(url, {"delete": info["id"]})
        self.assertEqual(r.status_code, 409)
        self.assertTrue(default_storage.exists(info["name"]))
        self.assertIn(info["name"], referenced_media_names())
        self.send(about)
        self.send(about, **{"home:about_image": spare["name"]})  # now only in an earlier version
        self.assertEqual(self.client.post(url, {"delete": info["id"]}).status_code, 409)
        delete_file(info["name"])
        self.assertTrue(default_storage.exists(info["name"]))
        unused = self.upload(picture("unused.jpg", (9, 9, 9)))
        self.assertEqual(self.client.post(url, {"delete": unused["id"]}).json(), {"ok": True})
        self.assertFalse(default_storage.exists(unused["name"]))

    def test_deleting_a_product_keeps_a_picture_the_homepage_uses(self):
        photo = self.ring.images.first()
        name = photo.image.name
        r = self.client.post(reverse("dashboard:home_media"), {"use": name})
        self.assertEqual(r.json()["picture"]["name"], name)  # the same file, no copy
        r = self.send(self.builtin("about"), **{"home:about_image": name})
        self.assertTrue(r.json().get("ok"))
        photo.delete()
        self.assertTrue(default_storage.exists(name))
        copies = MediaAsset.objects.get(file=name).variants.values()
        self.assertTrue(any(default_storage.url(n) in self.home() for n in copies))

    def test_only_pictures(self):
        url = reverse("dashboard:home_media")
        for name, body in (("page.jpg", b"<script>alert(1)</script>"), ("x.svg", b"<svg xmlns='http://www.w3.org/2000/svg' onload='x()'/>"), ("x.exe", GIF)):
            r = self.client.post(url, {"file": SimpleUploadedFile(name, body)})
            self.assertEqual(r.status_code, 400, name)
        self.assertEqual(self.client.post(url).status_code, 400)
        self.assertEqual(self.client.post(url, {"use": "../../etc/passwd"}).status_code, 400)
        self.assertFalse(MediaAsset.objects.exists())
        about = self.builtin("about")
        for name in ("../secret.jpg", "not/there.jpg", "https://evil.example/x.jpg", "data:image/png;base64,AAAA"):
            r = self.send(about, **{"home:about_image": name})
            self.assertEqual((r.status_code, list(r.json()["errors"])), (400, ["content.home:about_image"]), name)

    def test_customers_photos_are_not_offered(self):
        review = Review.objects.create(product=self.ring, name="A", rating=5, title="T", body="B", photo=picture("private.jpg"))
        self.assertNotIn(review.photo.name, media.website_pictures())
        names = [p["name"] for p in self.client.get(reverse("dashboard:home_media"), {"from": "website"}).json()["pictures"]]
        self.assertIn(self.ring.images.first().image.name, names)


class SafetyTests(EditorBase):
    def test_texts_are_escaped_and_scripts_have_no_way_in(self):
        section = self.added("custom_cards")
        evil = "</script><script>alert(1)</script>"
        document = self.document(section)
        document["items"][0]["values"]["row:title"] = evil
        self.assertEqual(self.send(section, document=document, heading=evil, text=evil).status_code, 200)
        self.assertNotIn("<script>alert(1)", self.home())
        self.assertNotIn("<script>alert(1)", self.client.get(reverse("dashboard:home_section_edit", args=[section.pk])).content.decode())
        for key, value in {"button_url": "javascript:alert(1)", "extras:css_class": 'x" onclick="y', "extras:css": "</style><script>",
                           "anchor": '"><script>', "background_colour": "red;background:url(//x)"}.items():
            r = self.send(section, **{key: value, "button_text": "Go"})
            self.assertEqual(r.status_code, 400, key)

    def test_design_takes_only_its_own_values(self):
        about = self.builtin("about")
        for design in ({"heading": {"size": {"d": "9px;}*{display:none"}}}, {"heading": {"colour": "url(x)"}}, {"heading": {"size": {"d": 99999}}},
                       {"heading": {"font": "Evil"}}):
            self.assertEqual(self.send(about, design=design).status_code, 400, design)
        r = self.send(about, design={"nothing": {"x": 1}, "heading": {"content": "x"}})
        self.assertEqual(r.status_code, 200)
        about.refresh_from_db()
        self.assertEqual(about.design, {})

    def test_own_css_needs_the_permission(self):
        about = self.builtin("about")
        self.assertEqual(self.send(about, **{"extras:css": "h1 { letter-spacing: 3px; }"}).status_code, 200)
        self.assertIn("letter-spacing: 3px", self.home())
        self.staff.user_permissions.remove(*self.staff.user_permissions.filter(codename="change_customstyle"))
        self.assertEqual(self.send(about, **{"extras:css": "h1 { color: red; }", "home:about_title": "Allowed"}).status_code, 200)
        about.refresh_from_db()
        self.assertEqual(about.extras["css"], "h1 { letter-spacing: 3px; }")  # texts yes, CSS no
        self.assertIn("Allowed", self.home())

    def test_everything_is_private_to_staff(self):
        hero = self.builtin("hero")
        self.send(hero, "save", **{"home:hero_heading": "Secret plan"})
        for url in (reverse("dashboard:home_preview"), reverse("dashboard:home_section_preview", args=[hero.pk])):
            self.assertIn("no-store", self.client.get(url)["Cache-Control"])
            for client in (self.shopper, Client()):
                r = client.get(url)
                self.assertEqual(r.status_code, 403)
                self.assertNotContains(r, "Secret plan", status_code=403)

    def test_order_of_requests_to_the_database_does_not_grow(self):
        self.home()
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection, ) as few:
            self.home()
        section = self.added("custom_icons")
        document = self.document(section)
        document["items"] = [{**documents.blank_item("custom_icons"), "values": {**documents.blank_item("custom_icons")["values"], "row:title": f"T{n}"}}
                             for n in range(12)]
        self.send(section, document=document)
        self.home()
        with CaptureQueriesContext(connection) as many:
            self.home()
        self.assertLessEqual(len(many), len(few) + 1)


class CustomCssTests(SimpleTestCase):
    def test_rules_stay_in_the_section(self):
        css = scoped("h1, .a > b { color: red } & { margin: 0 } @media (max-width: 600px) { p { color: blue } }", ".hs-1")
        self.assertEqual(re.findall(r"([^{}]+)\{[^{}]*\}", css.replace("@media (max-width: 600px) {", "").replace("@media (max-width: 600px){", ""))[0].strip(),
                         ".hs-1 h1,.hs-1 .a > b" if ".hs-1 h1,.hs-1" in css else ".hs-1 h1, .hs-1 .a > b")
        for selector in re.findall(r"(?:^|[{}])\s*([^{}@]+)\{", css):
            for part in selector.split(","):
                self.assertTrue(part.strip().startswith(".hs-1"), selector)

    def test_what_is_refused(self):
        for css in ("</style>", "h1 { color: red", "} body { display: none }", "@import url(//evil.example/x.css);", "h1 { background: url(https://evil.example/x) }",
                    "h1 { background: \\75rl(//x) }", "@font-face { src: url(/x) }", "h1 { color: 'red }", "h1 { color: red } /* open"):
            with self.subTest(css=css), self.assertRaises(CssError):
                scoped(css, ".hs-1")
        self.assertIn("/media/x.jpg", scoped("h1 { background: url(/media/x.jpg) }", ".hs-1"))


class MigrationTests(Base):
    def test_the_editor_data_is_valid_json(self):
        section = self.section()
        html = self.client.get(reverse("dashboard:home_section_edit", args=[section.pk])).content.decode()
        data = json.loads(re.search(r'<script id="editorData" type="application/json">(.*?)</script>', html, re.S).group(1))
        self.assertEqual(data["document"]["content"]["section:heading"], "Best Sellers")
