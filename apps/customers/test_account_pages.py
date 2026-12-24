"""Sign in, create account and password reset use the website's own header, footer and brand settings."""
import tomllib

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from apps.website.models import SiteSettings

PAGES = ["login", "register", "password_reset", "password_reset_done", "password_reset_complete"]


class AccountPageLayoutTests(TestCase):
    def setUp(self):
        SiteSettings.load()
        SiteSettings.objects.update(site_name="Test Jeweller", phone="+44 7000 999", colour_navy="#102030",
                                    header_button_text="BOOK ME", footer_col1_title="First column")

    def test_header_footer_and_colours_come_from_the_site_settings(self):
        """Django's LoginView puts its own "site" in the context, which used to empty all of this on /account/login/."""
        home = self.client.get("/").content.decode()
        for name in PAGES:
            html = self.client.get(reverse(f"customers:{name}")).content.decode()
            for text in ["--navy: #102030;", "BOOK ME", "tel:+447000999", "First column", "| Test Jeweller</title>"]:
                self.assertIn(text, html, f"{name}: {text}")
            self.assertEqual(html.split("<footer>")[1].split("</footer>")[0],
                             home.split("<footer>")[1].split("</footer>")[0], name)

    def test_login_errors_and_links(self):
        r = self.client.post(reverse("customers:login"), {"username": "no@test.com", "password": "wrong"})
        self.assertContains(r, "auth-error")
        self.assertContains(r, "--navy: #102030;")
        self.assertContains(r, reverse("customers:password_reset"))
        self.assertContains(r, reverse("customers:register"))

    def test_login_keeps_next(self):
        get_user_model().objects.create_user("a@test.com", "a@test.com", "x-Pass-12345")
        page = self.client.get(reverse("customers:login") + "?next=/wishlist/")
        self.assertContains(page, 'name="next" value="/wishlist/"')
        r = self.client.post(reverse("customers:login"), {"username": "a@test.com", "password": "x-Pass-12345",
                                                         "next": "/wishlist/"})
        self.assertRedirects(r, "/wishlist/")


class DependencyFilesTests(SimpleTestCase):
    def test_pyproject_and_requirements_list_the_same_packages(self):
        """Vercel installs pyproject.toml, every other host requirements.txt. A package in only one of them breaks a
        deployment ("No module named 'django'")."""
        with open(settings.BASE_DIR / "pyproject.toml", "rb") as fh:
            project = tomllib.load(fh)["project"]["dependencies"]
        with open(settings.BASE_DIR / "requirements.txt", encoding="utf-8") as fh:
            required = [line.strip() for line in fh if line.strip() and not line.startswith("#")]
        self.assertEqual(sorted(p.replace("'", '"') for p in project), sorted(required))
