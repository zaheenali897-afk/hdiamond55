"""The header and the footer of every page in the visual editor: same data as Site settings, Menus and Payment icons;
drafts stay private; the original header and footer stay as they are until something is published."""
import re

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.storage import default_storage
from django.test import Client
from django.urls import reverse

from apps.dashboard.tests.helpers import allow_staff
from apps.dashboard.tests.test_homepage_editor import EditorBase
from apps.dashboard.tests.test_homepage_management import picture
from apps.megamenu.models import MegaMenu
from apps.website.homepage import documents, schema
from apps.website.homepage.styles import css_of_section
from apps.website.models import HomeDraft, HomePage, HomeSection, NavLink, PaymentIcon, SiteSettings


class PartBase(EditorBase):
    def setUp(self):
        super().setUp()
        NavLink.objects.all().delete()
        for n, (where, label) in enumerate([("header", "Rings"), ("header", "Journal"), ("footer_1", "Shop all"), ("footer_2", "About us"),
                                            ("footer_3", "Contact"), ("footer_bottom", "Privacy"), ("footer_bottom", "Terms")]):
            NavLink.objects.create(location=where, label=label, url=f"/shop/?n={n}", sort_order=n)
        rows = HomeSection.ensure_parts()
        self.header, self.footer = rows["site_header"], rows["site_footer"]

    def page(self, url="/faqs/"):
        r = self.shopper.get(url)
        self.assertEqual(r.status_code, 200)
        return r.content.decode()


class PartTests(PartBase):
    def test_nothing_changes_until_something_is_published(self):
        with_rows = self.page()
        HomeSection.objects.filter(kind__in=HomeSection.PARTS).delete()
        self.assertEqual(self.page(), with_rows)
        self.assertIn("<header>", with_rows)
        self.assertIn("<footer>", with_rows)
        self.assertNotIn("data-item", with_rows)

    def test_opening_and_publishing_unchanged_keeps_the_page(self):
        before = self.page()
        for section in (self.header, self.footer):
            r = self.client.get(reverse("dashboard:home_section_edit", args=[section.pk]))
            self.assertEqual(r.status_code, 200)
            document = r.context["editor"]["document"]
            self.assertEqual(documents.clean(section, document), (document, {}))
            self.send(section, document=document)
        self.assertEqual(self.page(), before)

    def test_texts_are_those_of_site_settings(self):
        self.send(self.header, **{"site:announcement_left": "Free delivery <b>", "site:phone": "+44 20 7946 0000"})
        self.send(self.footer, **{"site:footer_col1_title": "Our rings", "site:facebook_url": "https://facebook.com/hd"})
        site = SiteSettings.load()
        self.assertEqual([site.announcement_left, site.phone, site.footer_col1_title], ["Free delivery <b>", "+44 20 7946 0000", "Our rings"])
        for url in ("/", "/faqs/", "/shop/"):
            html = self.page(url)
            self.assertIn("Free delivery &lt;b&gt;", html)
            self.assertIn("Our rings", html)
            self.assertIn("https://facebook.com/hd", html)
            self.assertEqual(html.count("tel:+442079460000"), 2)
        SiteSettings.objects.update(footer_col1_title="From the other page")
        self.assertEqual(self.document(self.footer)["content"]["site:footer_col1_title"], "From the other page")

    def test_links_are_those_of_the_menus(self):
        rings, journal = NavLink.objects.filter(location="header")
        document = self.document(self.header)
        self.assertEqual([i["key"] for i in document["menu"]], [f"link-{rings.pk}", f"link-{journal.pk}"])
        document["menu"].reverse()
        document["menu"][0]["values"]["row:label"] = "Stories"
        document["menu"][0]["design"] = {"link": {"colour": "#AA0011"}}
        document["menu"].append({**documents.blank_item("site_header", "menu"), "key": "new1"})
        document["menu"][2]["values"].update({"row:label": "Sale", "row:url": "/shop/?label=sale", "row:open_in_new_tab": True})
        self.send(self.header, document=document)
        links = list(NavLink.objects.filter(location="header"))
        self.assertEqual([x.label for x in links], ["Stories", "Rings", "Sale"])
        self.assertEqual({rings.pk, journal.pk}, {x.pk for x in links[:2]})
        self.assertEqual(NavLink.objects.filter(location__startswith="footer").count(), 5)
        html = self.page()
        self.assertLess(html.index(">STORIES</a>"), html.index(">RINGS</a>"))
        self.assertIn(f'data-item="link-{journal.pk}"', html)
        self.assertRegex(html, rf'\.hs-{self.header.pk}:not\(#_\) [^{{}}]*\[data-item="link-{journal.pk}"\] > a\{{[^}}]*color:#AA0011')

        document = self.document(self.footer)
        self.assertEqual([len(document[name]) for name in ("links1", "links2", "links3", "legal_links")], [1, 1, 1, 2])
        document["links2"] = []
        document["legal_links"][1]["values"]["row:is_active"] = False
        self.send(self.footer, document=document)
        html = self.page()
        self.assertNotIn("About us", html)
        self.assertNotIn("Terms", html[html.index("footer-legal"):])
        self.assertEqual(NavLink.objects.filter(location="header").count(), 3)

    def test_a_link_with_a_mega_menu_is_never_deleted(self):
        rings = NavLink.objects.get(label="Rings")
        menu = MegaMenu.objects.create(name="Rings", nav_link=rings)
        editor = self.client.get(reverse("dashboard:home_section_edit", args=[self.header.pk])).context["editor"]
        self.assertEqual(editor["locked"], [f"link-{rings.pk}"])
        document = editor["document"]
        document["menu"] = [i for i in document["menu"] if i["key"] != f"link-{rings.pk}"]
        self.send(self.header, document=document)
        menu.refresh_from_db()
        self.assertEqual(menu.nav_link, rings)
        document = self.document(self.header)
        next(i for i in document["menu"] if i["key"] == f"link-{rings.pk}")["values"]["row:is_active"] = False
        self.send(self.header, document=document)
        self.assertNotIn(">RINGS</a>", self.page())
        self.assertTrue(MegaMenu.objects.filter(pk=menu.pk, nav_link=rings).exists())

    def test_drafts_are_private_and_shown_in_the_previews(self):
        self.send(self.header, "save", **{"site:announcement_center": "Secret sale"})
        self.assertNotIn("Secret sale", self.page())
        self.assertNotEqual(SiteSettings.load().announcement_center, "Secret sale")
        for url in (reverse("dashboard:home_preview"), reverse("dashboard:home_section_preview", args=[self.header.pk])):
            self.assertContains(self.client.get(url), "Secret sale")
            for client in (self.shopper, Client()):
                self.assertNotContains(client.get(url), "Secret sale", status_code=403)
        self.assertContains(self.client.get(reverse("dashboard:home_sections")), "1 draft")
        self.client.post(reverse("dashboard:home_publish_all"))
        self.assertIn("Secret sale", self.page())
        self.assertFalse(HomeDraft.objects.exists())

    def test_live_preview_marks_the_elements_and_saves_nothing(self):
        document = self.document(self.footer)
        document["content"]["site:footer_note"] = "Only in the preview"
        for whole in (True, False):
            r = self.client.post(reverse("dashboard:home_section_preview", args=[self.footer.pk]), {"document": document, "whole": whole}, "application/json")
            html = r.json()["html"]
            self.assertEqual(r.json()["errors"], {})
            self.assertIn("Only in the preview", html)
            self.assertIn(f'<footer class="hs-{self.footer.pk}" data-section="{self.footer.pk}"', html)
            self.assertEqual("<header" in html, whole)
            self.assertIn('data-item="link-', html)
        self.assertNotIn("Only in the preview", self.page())

    def test_the_shared_phone_number_keeps_the_other_draft_up_to_date(self):
        self.send(self.footer, "save", **{"site:footer_note": "Draft note"})
        self.send(self.header, **{"site:phone": "+44 1"})
        draft = documents.draft_of(self.footer)
        self.assertFalse(documents.is_stale(self.footer, draft))
        self.assertEqual(draft.data["content"]["site:phone"], "+44 1")
        self.send(self.header, "save", **{"site:phone": "+44 2"})
        self.client.post(reverse("dashboard:home_publish_all"))
        self.assertEqual([SiteSettings.load().phone, SiteSettings.load().footer_note], ["+44 2", "Draft note"])
        self.send(self.footer, "save", **{"site:phone": "+44 3"})
        self.send(self.header, **{"site:phone": "+44 4"})
        self.assertTrue(documents.is_stale(self.footer, documents.draft_of(self.footer)))  # changed in both: asks first

    def test_earlier_versions(self):
        self.send(self.footer, **{"site:footer_note": "One"}, design={"note": {"colour": "#123456"}})
        self.send(self.footer, **{"site:footer_note": "Two"}, design={"note": {"colour": "#654321"}})
        first = self.footer.revisions.order_by("pk")[1] if self.footer.revisions.count() > 2 else self.footer.revisions.order_by("pk").first()
        self.assertEqual(first.data["content"]["site:footer_note"], "One")
        self.client.post(reverse("dashboard:home_section_draft", args=[self.footer.pk]), {"action": "restore", "revision": first.pk}, "application/json")
        self.assertIn("Two", self.page())
        self.send(self.footer)
        self.assertIn("One", self.page())
        self.assertIn("#123456", self.page())

    def test_what_is_refused(self):
        for section, field, value in ((self.header, "site:header_button_url", "javascript:alert(1)"), (self.header, "site:phone", ""), (self.footer, "site:email", "nobody"),
                                      (self.footer, "site:facebook_url", "javascript:alert(1)"), (self.footer, "site:instagram_url", "/insta"),
                                      (self.header, "site:logo", "../secret.png"), (self.footer, "extras:button_url", "//evil.example")):
            with self.subTest(field=field):
                document = self.document(section)
                document["content"][field] = value
                r = self.client.post(reverse("dashboard:home_section_draft", args=[section.pk]), {"action": "publish", "document": document}, "application/json")
                self.assertEqual(r.status_code, 400)
                self.assertIn(f"content.{field}", r.json()["errors"])
        document = self.document(self.header)
        document["menu"][0]["values"]["row:url"] = "javascript:alert(1)"
        r = self.client.post(reverse("dashboard:home_section_draft", args=[self.header.pk]), {"action": "publish", "document": document}, "application/json")
        self.assertEqual(r.status_code, 400)

    def test_they_are_not_sections_of_the_homepage(self):
        listed = self.client.get(reverse("dashboard:home_sections"))
        self.assertNotIn(self.header.pk, [s.pk for s in listed.context["sections"]])
        self.assertContains(listed, reverse("dashboard:home_section_edit", args=[self.header.pk]))
        for name, args in (("toggle", []), ("duplicate", []), ("delete", []), ("move", ["up"])):
            self.client.post(reverse(f"dashboard:home_section_{name}", args=[self.header.pk, *args]))
        self.header.refresh_from_db()
        self.assertTrue(self.header.is_visible)
        self.assertEqual(HomeSection.objects.filter(kind="site_header").count(), 1)
        self.assertEqual(self.page("/").count("<header"), 1)
        self.assertRedirects(self.client.get(reverse("dashboard:home_header")), reverse("dashboard:home_section_edit", args=[self.header.pk]))
        self.assertRedirects(self.client.get(reverse("dashboard:home_footer")), reverse("dashboard:home_section_edit", args=[self.footer.pk]))

    def test_order_icons_words_and_added_elements(self):
        document = self.document(self.header)
        document["design"]["order"] = ["bag", "search", "wish", "account"]
        document["content"].update({"extras:wish_label": "Saved", "extras:bag_icon": "fa-solid fa-crown", "extras:account_label": ""})
        document["blocks"] = [{**documents.blank_item("site_header", "blocks"), "key": "b1"}]
        document["blocks"][0]["values"].update({"row:type": "text", "row:text": "Closed on <i>Monday</i>"})
        self.send(self.header, document=document)
        html = self.page()
        self.assertLess(html.index("fa-crown"), html.index("searchToggle"))
        self.assertIn("<p>Saved</p>", html)
        self.assertNotIn("<p>Account</p>", html)
        self.assertLess(html.index("Closed on &lt;i&gt;Monday"), html.index('class="navbar"'))
        self.assertIn("css/home-editor.css", html)

    def test_payment_icons(self):
        self.client.post(reverse("dashboard:home_media"), {"file": picture("visa.png", fmt="PNG")})
        name = self.client.get(reverse("dashboard:home_media")).json()["pictures"][0]["name"]
        PaymentIcon.objects.all().delete()
        document = self.document(self.footer)
        document["payment_icons"] = [{**documents.blank_item("site_footer", "payment_icons"), "key": "n1"}]
        document["payment_icons"][0]["values"].update({"row:name": "Visa", "row:image": name})
        self.send(self.footer, document=document)
        self.assertEqual(PaymentIcon.objects.get().image.name, name)
        self.assertIn(default_storage.url(name), self.page())

    def test_staff_need_every_permission_of_the_data(self):
        user = get_user_model().objects.create_user("some@test.com", "some@test.com", "Some-Pass-12345", is_staff=True)
        allow_staff()
        user.user_permissions.set(Permission.objects.filter(codename__in=["view_homesection", "change_homesection"]))
        client = Client()
        client.force_login(user)
        self.send(self.header, "save", **{"site:announcement_left": "Owner draft"})
        listed = client.get(reverse("dashboard:home_sections"))
        self.assertEqual((listed.status_code, listed.context["parts"], listed.context["drafts"]), (200, [], 0))
        for name in ("home_section_edit", "home_section_preview"):
            self.assertEqual(client.get(reverse(f"dashboard:{name}", args=[self.header.pk])).status_code, 403)
        self.assertEqual(client.get(reverse("dashboard:home_header")).status_code, 403)
        r = client.post(reverse("dashboard:home_section_draft", args=[self.header.pk]), {"action": "publish", "document": self.document(self.header)}, "application/json")
        self.assertEqual(r.status_code, 403)
        self.assertNotContains(client.get(reverse("dashboard:home_preview")), "Owner draft")
        client.post(reverse("dashboard:home_publish_all"))
        self.assertNotIn("Owner draft", self.page())
        self.assertEqual(client.get(reverse("dashboard:home_section_edit", args=[self.builtin("hero").pk])).status_code, 200)

    def test_number_of_database_requests(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        self.page()
        with CaptureQueriesContext(connection) as few:
            self.page()
        document = self.document(self.footer)
        document["links1"] = [{**documents.blank_item("site_footer", "links1"), "key": f"n{n}", "design": {"link": {"colour": "#112233"}}} for n in range(12)]
        self.send(self.footer, document=document)
        with CaptureQueriesContext(connection) as many:
            self.page()
        self.assertLessEqual(len(many), len(few))


class PartStyleTests(PartBase):
    def test_every_control_writes_css_inside_its_part(self):
        fixed = {"colour": "#12AB34", "focus": [10, 20], "bool": True, "image": "x.jpg"}
        for kind in HomeSection.PARTS:
            for element in [*schema.elements_of(kind), schema.section_element(kind)]:
                for control in schema.STYLE[element.style]:
                    one = fixed.get(control["type"]) or (control["choices"][-1][0] if control["type"] == "select" else control["max"])
                    if control["name"] in ("bg_direction", "bg_size", "bg_position", "bg_repeat"):
                        continue  # only with a second colour or a picture
                    value = {d: one for d in "dtm"} if control["dev"] else one
                    section = HomeSection(pk=7, kind=kind, design={element.key: {control["name"]: value}})
                    css = css_of_section(section)
                    with self.subTest(kind=kind, element=element.key, control=control["name"]):
                        self.assertIn(":", css)
                        self.assertNotIn("overflow", css.replace("overflow:hidden", "") if element.style == "card" else css)
                        for selector in re.findall(r"([^{}@]+)\{[^{}]*\}", css):
                            self.assertTrue(selector.strip().startswith((".hs-7:not(#_)", ":where(.hs-7:not(#_)", ":root")), selector)

    def test_text_colour_background_and_custom_css(self):
        self.send(self.header, **{"section:text_colour": "#AA00BB", "section:background_colour": "#00FF11", "extras:css": "p { color: red }"})
        html = self.page()
        css = html[html.index(f".hs-{self.header.pk}"):html.index("</style>", html.index(f".hs-{self.header.pk}"))]
        for part in ("#AA00BB", "#00FF11"):
            self.assertIn(part, css)
        self.assertRegex(html, rf'<header class="hs-{self.header.pk}">')

    def test_homepage_texts_are_not_touched(self):
        before = HomePage.load().hero_heading
        self.send(self.footer, **{"site:footer_note": "x"})
        self.assertEqual(HomePage.load().hero_heading, before)
