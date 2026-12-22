"""The tablet/phone header, menu, footer and floating buttons, and desktop-only homepage animations."""
import os
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import NavLink, SiteSettings


def static_file(path):
    with open(os.path.join(settings.BASE_DIR, "static", path), encoding="utf-8") as fh:
        return fh.read()


class MobileMarkupTests(TestCase):
    def setUp(self):
        SiteSettings.load()

    def page(self, url="/"):
        return self.client.get(url).content.decode()

    def test_header_has_one_of_everything(self):
        """The mobile header is the original header restyled, not a second copy."""
        html = self.page()
        for text in ["<header>", "<footer>", 'id="menuToggle"', 'id="siteMenu"', 'id="headerSearch"', 'class="logo">\n']:
            self.assertEqual(html.count(text), 1, text)
        for url in [reverse("wishlist:list"), reverse("cart:detail"), "/book-appointment/"]:
            self.assertIn(f'data-href="{url}"', html)

    def test_menu_shows_dashboard_links_and_account(self):
        NavLink.objects.create(location="header", label="Test rings", url="/shop/?q=test")
        menu = self.page().split('id="siteMenu"')[1].split("</header>")[0]
        self.assertIn('href="/shop/?q=test">TEST RINGS</a>', menu)
        self.assertIn(reverse("customers:login"), menu)
        self.client.force_login(get_user_model().objects.create_user("a@test.com", "a@test.com", "x-Pass-12345"))
        self.assertIn(reverse("customers:account"), self.page().split('id="siteMenu"')[1].split("</header>")[0])

    def test_whatsapp_uses_the_number_of_the_dashboard(self):
        SiteSettings.objects.update(whatsapp_number="+44 (7000) 111-222")
        self.assertIn('href="https://wa.me/447000111222"', self.page())
        self.assertIn('href="https://wa.me/447000111222"', self.page("/contact/"))
        SiteSettings.objects.update(whatsapp_number="")
        self.assertNotIn("wa.me", self.page())

    def test_footer_shows_everything_from_the_dashboard(self):
        SiteSettings.objects.update(
            footer_contact_title="Contact Us", opening_hours="Mon 9-5", opening_hours_note="Sunday closed", phone="+44 7000 999",
            email="x@shop.test", address="1 Test Street", footer_button_text="Come in", footer_note="A note",
            copyright_text="© Test", credit_text="By someone", instagram_url="https://instagram.com/test")
        for location in ["footer_1", "footer_2", "footer_3", "footer_bottom"]:
            NavLink.objects.create(location=location, label=f"Link {location}", url=f"/{location}/")
        footer = self.page().split("<footer>")[1].split("</footer>")[0]
        for text in ["Contact Us", "Mon 9-5", "Sunday closed", "tel:+447000999", "mailto:x@shop.test", "1 Test Street",
                     "Come in", "A note", "© Test", "By someone", "https://instagram.com/test", 'href="/footer_1/"',
                     'href="/footer_2/"', 'href="/footer_3/"', 'href="/footer_bottom/"']:
            self.assertIn(text, footer)


class NoMobileMotionTests(TestCase):
    def test_animation_files_are_only_started_by_the_desktop_loader(self):
        html = self.client.get("/").content.decode()
        started = re.findall(r'<script[^>]*\ssrc="([^"]+)"', html)
        self.assertTrue(any("js/home-animations.js" in src for src in started))
        for name in ["gsap", "ScrollTrigger", "js/file.js", "animation-fixes"]:
            self.assertFalse([src for src in started if name in src], name)
        for link in re.findall(r'<link rel="preload"[^>]*>', html):
            self.assertIn("min-width: 1001px", link)

    def test_other_pages_have_no_animation_files(self):
        self.assertNotContains(self.client.get(reverse("products:shop")), "gsap")

    def test_loader_and_styles_agree_on_what_mobile_is(self):
        for path in ["js/home-animations.js", "js/site-mobile.js", "css/responsive.css"]:
            text = static_file(path)
            self.assertIn("(max-width: 1000px)", text)
            self.assertIn("(hover: none) and (pointer: coarse)", text)

    def test_mobile_only_parts_are_hidden_on_desktop(self):
        self.assertIn(".m-only { display: none; }", static_file("css/site-extra.css"))
