"""Safe redirect after registration, and login rate limiting."""
import threading
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.db import ProgrammingError, connection
from django.test import Client, RequestFactory, TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from . import throttle
from .models import LoginThrottle

User = get_user_model()
GOOD = "Right-Pass-9988"
SITES = {"customer": "/account/login/", "dashboard": "/dashboard/login/", "admin": "/django-admin/login/"}


class RegisterRedirectTests(TestCase):
    def register(self, next_url, email="n@test.com", **extra):
        return self.client.post(reverse("customers:register"), {
            "first_name": "A", "last_name": "B", "email": email, "password1": GOOD, "password2": GOOD},
            query_params={"next": next_url}, **extra)

    def test_other_websites_are_refused(self):
        bad = ["https://evil.example/", "//evil.example/", "http:evil.example", "https:///evil.example", "/\\evil.example",
               "\\\\evil.example", "javascript:alert(1)", "https://testserver@evil.example/", " //evil.example",
               "https://testserver.evil.example/", ""]
        for i, url in enumerate(bad):
            with self.subTest(url=url):
                r = self.register(url, f"n{i}@test.com")
                self.assertRedirects(r, reverse("customers:account"), fetch_redirect_response=False)
                self.client.logout()

    def test_own_pages_still_work(self):
        r = self.register("/checkout/")
        self.assertRedirects(r, "/checkout/", fetch_redirect_response=False)

    def test_no_downgrade_to_http(self):
        r = self.register("http://testserver/checkout/", secure=True)
        self.assertRedirects(r, "/account/", fetch_redirect_response=False)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])  # fast tests only
class ThrottleTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser("boss@test.com", "boss@test.com", GOOD)
        self.other = User.objects.create_superuser("two@test.com", "two@test.com", GOOD)

    def login(self, username="boss@test.com", password="wrong", site="customer", ip="10.0.0.1", client=None):
        """A new browser (no cookies) every time, unless a client is given."""
        return (client or Client()).post(SITES[site], {"username": username, "password": password}, REMOTE_ADDR=ip)

    def assertBlocked(self, r):
        self.assertContains(r, "Too many sign-in attempts")
        self.assertNotIn("_auth_user_id", r.client.session)

    def assertSignedIn(self, r):
        self.assertEqual(r.status_code, 302)
        self.assertIn("_auth_user_id", r.client.session)

    def test_blocked_after_five_on_every_login_page_even_with_the_right_password(self):
        for site in SITES:
            with self.subTest(site=site):
                LoginThrottle.objects.all().delete()
                for _ in range(5):
                    self.assertNotContains(self.login(site=site), "Too many")
                self.assertBlocked(self.login(site=site))
                self.assertBlocked(self.login(site=site, password=GOOD))

    def test_the_three_login_pages_share_one_count(self):
        for site in ["customer", "customer", "dashboard", "dashboard", "admin"]:
            self.login(site=site)
        for site in SITES:
            self.assertBlocked(self.login(site=site, password=GOOD))

    def test_letter_case_and_username_or_email_share_one_count(self):
        User.objects.filter(pk=self.user.pk).update(username="boss")
        for name in ["boss", "BOSS", " boss ", "boss@test.com", "Boss@Test.com"]:
            self.login(name)
        self.assertBlocked(self.login("boss@test.com", GOOD))

    def test_other_account_and_other_connection_are_not_blocked(self):
        for _ in range(6):
            self.login()
        self.assertSignedIn(self.login("two@test.com", GOOD))
        self.assertSignedIn(self.login(password=GOOD, ip="10.0.0.2"))

    def test_connection_limit_across_accounts(self):
        for i in range(20):
            self.assertNotContains(self.login(f"nobody{i}@test.com"), "Too many")
        self.assertBlocked(self.login("two@test.com", GOOD))
        self.assertSignedIn(self.login("two@test.com", GOOD, ip="10.0.0.2"))

    def test_unknown_accounts_get_the_same_answers(self):
        answers = []
        for name in ["boss@test.com", "nobody@test.com"]:
            LoginThrottle.objects.all().delete()
            answers.append([str(self.login(name).context["form"].non_field_errors()) for _ in range(7)])
        self.assertEqual(answers[0], answers[1])

    def test_unblocked_after_fifteen_minutes(self):
        for _ in range(6):
            self.login()
        LoginThrottle.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertSignedIn(self.login(password=GOOD))

    def test_fifteen_minutes_start_at_the_first_wrong_password(self):
        self.login()
        first = list(LoginThrottle.objects.order_by("pk").values_list("expires_at", flat=True))
        self.login()
        self.assertEqual(list(LoginThrottle.objects.order_by("pk").values_list("expires_at", flat=True)), first)

    def test_success_clears_the_account_count_but_not_other_guesses_of_the_connection(self):
        for _ in range(4):
            self.login()
        self.assertSignedIn(self.login(password=GOOD))
        for _ in range(5):
            self.assertNotContains(self.login(), "Too many")
        self.assertEqual(max(LoginThrottle.objects.values_list("failures", flat=True)), 9)  # connection: 4 + 5

    def test_sessions_and_bag_are_separate_and_nothing_personal_is_stored(self):
        shopper = Client()
        session = shopper.session
        session["cart"] = {"1:0:0:0:0": 2}
        session.save()
        before = list(Session.objects.values_list("session_key", "session_data"))
        for _ in range(6):
            self.login(client=shopper)
        self.assertEqual(shopper.session["cart"], {"1:0:0:0:0": 2})
        self.assertEqual(list(Session.objects.values_list("session_key", "session_data")), before)
        LoginThrottle.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        throttle.remove_expired()
        self.assertFalse(LoginThrottle.objects.exists())
        self.assertEqual(list(Session.objects.values_list("session_key", "session_data")), before)
        self.login()
        for key in LoginThrottle.objects.values_list("key", flat=True):
            self.assertRegex(key, r"^[0-9a-f]{64}$")

    def test_login_still_works_before_the_migration_is_applied(self):
        with mock.patch.object(LoginThrottle.objects, "get_or_create", side_effect=ProgrammingError("no table")), \
                self.assertLogs("apps.customers.throttle", "ERROR"):
            self.assertSignedIn(self.login(password=GOOD))
            self.assertContains(self.login(), "enter a correct")

    def test_client_ip_cannot_be_forged(self):
        def ip(**meta):
            return throttle.client_ip(RequestFactory().get("/", **meta))
        fake = {"HTTP_X_FORWARDED_FOR": "1.1.1.1, 9.9.9.9", "REMOTE_ADDR": "10.0.0.1"}
        with override_settings(IS_VERCEL=False, SECURE_PROXY_SSL_HEADER=None):
            self.assertEqual(ip(**fake), "10.0.0.1")
        with override_settings(IS_VERCEL=False, SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https")):
            self.assertEqual(ip(**fake), "9.9.9.9")
        with override_settings(IS_VERCEL=True):
            self.assertEqual(ip(HTTP_X_FORWARDED_FOR="8.8.8.8", REMOTE_ADDR="127.0.0.1"), "8.8.8.8")
        self.assertEqual(ip(REMOTE_ADDR="2001:db8:1:2:3::4"), ip(REMOTE_ADDR="2001:db8:1:2:ffff::9"))


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentLoginTests(TransactionTestCase):
    """PostgreSQL only: separate connections, like separate Vercel instances."""

    def test_simultaneous_guesses_cannot_pass_the_limit(self):
        request = RequestFactory().post("/", REMOTE_ADDR="10.0.0.1")
        start, results = threading.Barrier(16), []

        def guess():
            try:
                start.wait()
                results.append(throttle.reserve_attempt(request, "boss@test.com"))
            finally:
                connection.close()
        threads = [threading.Thread(target=guess) for _ in range(16)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual((results.count(True), results.count(False)), (5, 11))
