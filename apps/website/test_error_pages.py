"""Every error page a visitor can meet is the snowed-in scene, with its own numerals and the right status code."""
import re

from django.contrib.staticfiles import finders
from django.core.exceptions import SuspiciousOperation
from django.db import OperationalError
from django.http import HttpResponse, HttpResponseNotAllowed
from django.template.loader import render_to_string
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import include, path


def broken(request):
    raise RuntimeError("secret detail")


def bad(request):
    raise SuspiciousOperation("secret detail")


def no_database(request):
    raise OperationalError("secret detail")


urlpatterns = [
    path("t/broken/", broken), path("t/bad/", bad), path("t/no-database/", no_database),
    path("t/form/", lambda request: HttpResponse("ok")),
    path("t/post-only/", lambda request: HttpResponseNotAllowed(["POST"])),
    path("", include("config.urls")),
]


class TemplateTests(SimpleTestCase):  # SimpleTestCase: any database query fails the test
    def test_every_page_renders_without_database_or_context(self):
        for name in ("400", "403", "403_csrf", "404", "405", "500", "503"):
            with self.subTest(name):
                html = render_to_string(f"{name}.html")
                self.assertIn(f'data-code="{name[:3]}"', html)
                self.assertIn('href="/"', html)
                self.assertRegex(html, r'data-last="[^"]+"')
                self.assertRegex(html, r'<h1 id="h">[^<]+</h1>')
                self.assertNotRegex(html, r'(src|href)="https?://')

    def test_the_built_files_exist(self):
        for name in re.findall(r"error-page/[\w.-]+", render_to_string("404.html")) + ["error-page/Onest-Variable.woff2"]:
            self.assertIsNotNone(finders.find(name), name)


@override_settings(ROOT_URLCONF=__name__, DEBUG=False)
class ErrorPageTests(TestCase):
    def setUp(self):
        self.client = Client(raise_request_exception=False)

    def check(self, response, code):
        self.assertContains(response, f'data-code="{code}"', status_code=code)
        self.assertNotContains(response, "secret detail", status_code=code)

    def test_status_codes(self):
        for url, code in (("/no-such-page/", 404), ("/t/bad/", 400), ("/t/broken/", 500), ("/t/no-database/", 503)):
            with self.subTest(url):
                self.check(self.client.get(url), code)

    def test_dashboard_stays_a_generic_403(self):
        response = self.client.get("/dashboard/")
        self.check(response, 403)
        self.assertNotRegex(response.content.decode().lower(), "admin|dashboard|sign in|log in")

    def test_expired_form(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post("/t/form/")
        self.check(response, 403)
        self.assertContains(response, "this form was not sent", status_code=403)

    def test_method_not_allowed_is_a_page_for_browsers_only(self):
        response = self.client.get("/t/post-only/", HTTP_ACCEPT="text/html,*/*")
        self.check(response, 405)
        self.assertEqual(response["Allow"], "POST")
        self.assertEqual(self.client.get("/t/post-only/", HTTP_ACCEPT="application/json").content, b"")
