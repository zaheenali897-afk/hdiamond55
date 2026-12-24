"""Dashboard › Owner email settings: only the owner, only a verified address, no way around it."""
import importlib
import re
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.dashboard import owner
from apps.dashboard.models import OwnerAccount, OwnerEmailChange

User = get_user_model()
OLD, NEW, PASSWORD = "old@shop.test", "new@shop.test", "Str0ng-owner-pass"


class OwnerEmailTests(TestCase):
    def setUp(self):
        self.url = reverse("dashboard:owner_email")
        self.home = reverse("dashboard:home")
        self.user = User.objects.create_superuser("boss", OLD, PASSWORD)
        self.record = OwnerAccount.objects.create(user=self.user, email=OLD)
        self.client.force_login(self.user)

    def post(self, action, client=None, **data):
        return (client or self.client).post(self.url, {"action": action, **data}, follow=True)

    def start(self, email=NEW, password=PASSWORD):
        return self.post("start", new_email=email, password=password)

    def code(self):
        return re.search(r"code is (\d{6})", mail.outbox[-1].body)[1]

    def wrong(self):
        return "111111" if self.code() != "111111" else "222222"

    def later(self, **delta):
        """Move the requests into the past."""
        for row in OwnerEmailChange.objects.all():
            OwnerEmailChange.objects.filter(pk=row.pk).update(
                created_at=row.created_at - timedelta(**delta), expires_at=row.expires_at - timedelta(**delta))

    def assertUnchanged(self):
        self.user.refresh_from_db()
        self.record.refresh_from_db()
        self.assertEqual((self.user.email, self.user.username, self.record.email), (OLD, "boss", OLD))
        self.assertTrue(owner.is_owner(self.user))

    def sign_in(self, name, password=PASSWORD):
        client = Client()
        client.post(reverse("customers:login"), {"username": name, "password": password})
        return client

    def change(self):
        self.start()
        self.post("verify", code=self.code())
        return self.post("confirm", password=PASSWORD)

    # ---- the whole way ----
    def test_successful_change(self):
        phone = self.sign_in("boss")
        self.assertEqual(phone.get(self.home).status_code, 200)
        self.start()
        self.assertEqual(mail.outbox[-1].to, [NEW])
        self.assertUnchanged()
        self.assertContains(self.post("verify", code=self.code()), "Confirm the change")
        self.assertUnchanged()
        response = self.post("confirm", password=PASSWORD)
        self.assertContains(response, f"Sign in with {NEW}")
        self.user.refresh_from_db()
        self.record.refresh_from_db()
        self.assertEqual((self.user.email, self.user.username, self.record.email), (NEW, NEW, NEW))
        self.assertTrue(self.record.verified_at and self.record.changed_at)
        # the old address is told, without the new address in full
        self.assertEqual(mail.outbox[-1].to, [OLD])
        self.assertNotIn(NEW, mail.outbox[-1].body)
        # signed out here and on the other device
        self.assertEqual(self.client.get(self.home).status_code, 403)
        self.assertEqual(phone.get(self.home).status_code, 403)
        # the old address and the old username are out; the new address is in, in any letter case
        for name in (OLD, "boss"):
            self.assertEqual(self.sign_in(name).get(self.home).status_code, 403)
        client = self.sign_in(NEW.upper())
        self.assertEqual(client.get(self.home).status_code, 200)
        self.assertEqual(client.get(reverse("admin:index")).status_code, 200)
        self.assertContains(self.sign_in(NEW).get(self.url), "Verified")

    def test_verifying_the_current_address(self):
        self.start(OLD)
        self.post("verify", code=self.code())
        self.post("confirm", password=PASSWORD)
        self.record.refresh_from_db()
        self.assertTrue(self.record.verified_at)
        self.assertIsNone(self.record.changed_at)
        self.assertEqual(len(mail.outbox), 1)

    # ---- codes ----
    def test_wrong_codes_are_limited(self):
        self.start()
        good, bad = self.code(), self.wrong()
        self.assertContains(self.post("verify", code=bad), "4 attempts left")
        for _ in range(4):
            response = self.post("verify", code=bad)
        self.assertContains(response, "Too many wrong codes")
        self.assertContains(self.post("verify", code=good), "expired")
        self.assertUnchanged()

    def test_expired_code_and_expired_confirmation(self):
        self.start()
        self.later(minutes=11)
        self.assertContains(self.post("verify", code=self.code()), "expired")
        self.start()
        self.post("verify", code=self.code())
        self.later(minutes=16)
        self.assertContains(self.post("confirm", password=PASSWORD), "Verify the new address first")
        self.assertUnchanged()

    def test_resend_is_limited_and_replaces_the_code(self):
        self.start()
        first = self.code()
        self.assertContains(self.post("resend"), "wait a minute")
        self.assertEqual(len(mail.outbox), 1)
        self.later(seconds=61)
        with mock.patch("apps.dashboard.owner.secrets.randbelow", return_value=(int(first) + 1) % 10 ** 6):
            self.post("resend")
        self.assertContains(self.post("verify", code=first), "not correct")
        for _ in range(3):
            self.later(seconds=61)
            self.post("resend")
        self.later(seconds=61)
        self.assertContains(self.post("resend"), "Too many codes")
        self.post("cancel")  # starting again doesn't reset the limit
        self.assertContains(self.start(), "Too many codes")
        self.assertEqual(len(mail.outbox), 5)

    def test_code_is_never_stored_or_shown(self):
        with self.assertNoLogs("apps", "INFO"):
            response = self.start()
        code = self.code()
        self.assertNotContains(response, code)
        self.assertNotIn(code, str(list(OwnerEmailChange.objects.values_list("code_hash", "new_email", "old_email"))))

    def test_confirm_needs_a_verified_code(self):
        self.start()
        self.assertContains(self.post("confirm", password=PASSWORD), "Verify the new address first")
        self.post("cancel")
        self.assertContains(self.post("verify", code=self.code()), "expired")
        self.assertUnchanged()

    # ---- password ----
    def test_password_is_required_at_both_ends(self):
        self.assertContains(self.start(password="wrong"), "password is not correct")
        self.assertEqual(len(mail.outbox), 0)
        self.start()
        self.post("verify", code=self.code())
        self.assertContains(self.post("confirm", password="wrong"), "password is not correct")
        self.assertContains(self.post("confirm"), "fill in")
        self.assertUnchanged()

    def test_wrong_passwords_are_limited(self):
        for _ in range(5):
            self.start(password="wrong")
        self.assertContains(self.start(), "Too many wrong passwords")
        self.assertEqual(len(mail.outbox), 0)

    def test_a_new_password_cancels_a_waiting_code(self):
        self.start()
        self.user.set_password("Another-pass-77")
        self.user.save()
        self.client.force_login(self.user)
        self.assertContains(self.post("verify", code=self.code()), "not correct")

    # ---- other people ----
    def test_only_the_owner(self):
        customer = User.objects.create_user("c@shop.test", "c@shop.test", PASSWORD)
        staff = User.objects.create_user("staff", "s@shop.test", PASSWORD, is_staff=True)
        staff.user_permissions.set(Permission.objects.all())
        second = User.objects.create_superuser("second", "second@shop.test", PASSWORD)
        for user in (customer, staff, second):
            client = Client()
            client.force_login(user)
            self.assertEqual(client.get(self.url).status_code, 403)
            for action in ("start", "resend", "verify", "confirm"):
                response = self.post(action, client, new_email="evil@x.test", password=PASSWORD, code="123456")
                self.assertEqual(response.status_code, 403, (user.username, action))
        self.assertEqual(Client().post(self.url, {"action": "start"}).status_code, 403)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.user)
        self.assertEqual(strict.post(self.url, {"action": "start"}).status_code, 403)
        self.assertEqual(len(mail.outbox), 0)
        self.assertUnchanged()

    def test_other_superusers_and_staff_have_no_admin_access(self):
        second = User.objects.create_superuser("second", "second@shop.test", PASSWORD)
        staff = User.objects.create_user("staff", "s@shop.test", PASSWORD, is_staff=True)
        for user in (second, staff):
            client = Client()
            client.force_login(user)
            self.assertEqual(client.get(self.home).status_code, 403)
        client.force_login(second)
        self.assertEqual(client.get(reverse("admin:index")).status_code, 403)

    def test_registration_never_gives_admin_rights(self):
        def register(email):
            client = Client()
            client.post(reverse("customers:register"), {"first_name": "A", "last_name": "B", "email": email,
                                                        "password1": "Cust-pass-991", "password2": "Cust-pass-991"})
            return client
        self.start()
        self.post("verify", code=self.code())
        client = register(NEW.upper())  # somebody takes the address while the change is waiting
        self.assertEqual(client.get(self.home).status_code, 403)
        self.assertContains(self.post("confirm", password=PASSWORD), "already uses this address")
        self.assertUnchanged()
        User.objects.filter(email=NEW).delete()
        self.post("confirm", password=PASSWORD)
        register(NEW)
        self.assertEqual(User.objects.filter(email__iexact=NEW).count(), 1)
        client = register(OLD)  # the old address is free again, for an ordinary customer
        self.assertEqual(client.get(self.home).status_code, 403)
        self.assertFalse(User.objects.get(email=OLD).is_staff)

    def test_addresses_that_cannot_be_used(self):
        User.objects.create_user("c@shop.test", "c@shop.test", PASSWORD)
        self.assertContains(self.start("C@shop.test"), "already uses this address")
        self.assertContains(self.start("not-an-address"), "fill in")
        self.assertEqual(len(mail.outbox), 0)

    def test_the_owner_can_switch_staff_on_and_off(self):
        staff = User.objects.create_user("staff", "s@shop.test", PASSWORD, is_staff=True)
        client = Client()
        client.force_login(staff)
        self.assertContains(self.client.get(self.url), "Allow staff accounts")
        self.post("staff", password="wrong")
        self.assertEqual(client.get(self.home).status_code, 403)
        self.post("staff", password=PASSWORD)
        self.assertEqual(client.get(self.home).status_code, 200)
        self.assertEqual(client.get(self.url).status_code, 403)
        self.assertEqual(self.post("staff", client, password=PASSWORD).status_code, 403)
        self.post("staff", password=PASSWORD)
        self.assertEqual(client.get(self.home).status_code, 403)

    # ---- no way around it ----
    def test_profile_page_cannot_change_the_owner_address(self):
        self.client.post(reverse("customers:profile"), {"first_name": "Ann", "last_name": "B", "email": NEW})
        self.assertUnchanged()
        self.assertEqual(self.user.first_name, "Ann")

    def test_django_admin_cannot_change_the_owner(self):
        OwnerAccount.objects.update(staff_allowed=True)  # the least strict situation
        page = reverse("admin:auth_user_change", args=[self.user.pk])
        data = {"username": NEW, "email": NEW, "first_name": "Z", "date_joined_0": "2026-01-01", "date_joined_1": "10:00"}
        self.client.post(page, data)
        self.assertUnchanged()
        self.assertEqual(self.user.first_name, "Z")
        self.assertEqual(self.client.post(reverse("admin:auth_user_delete", args=[self.user.pk]), {"post": "yes"}).status_code, 403)
        staff = User.objects.create_user("staff", "s@shop.test", PASSWORD, is_staff=True)
        staff.user_permissions.set(Permission.objects.all())
        client = Client()
        client.force_login(staff)
        client.post(page, data)
        self.assertUnchanged()
        password = reverse("admin:auth_user_password_change", args=[self.user.pk])
        self.assertEqual(client.get(password).status_code, 403)
        own = reverse("admin:auth_user_change", args=[staff.pk])
        client.post(own, {**data, "username": "staff", "email": "s@shop.test", "is_active": "on", "is_staff": "on", "is_superuser": "on"})
        staff.refresh_from_db()
        self.assertFalse(staff.is_superuser)
        self.assertEqual(self.client.get(password).status_code, 200)  # the owner's own password page still works

    # ---- email problems, first owner, recovery ----
    def test_email_problems_change_nothing(self):
        with mock.patch("apps.website.emails.send_email", return_value=False):
            self.assertContains(self.start(), "could not be sent")
        self.assertIsNone(owner.pending_change(self.user))
        with override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend", DEBUG=False):
            self.assertContains(self.start(), "set up on this website")
        self.assertUnchanged()

    def test_without_a_recorded_owner(self):
        OwnerAccount.objects.all().delete()
        second = User.objects.create_superuser("second", "second@shop.test", PASSWORD)
        client = Client()
        client.force_login(second)
        self.assertEqual(client.get(self.home).status_code, 200)
        self.assertContains(self.client.get(self.url), "second@shop.test")
        self.change()
        self.assertEqual(OwnerAccount.objects.get().user, self.user)
        self.assertEqual(client.get(self.home).status_code, 403)

    def test_migration_records_the_only_admin(self):
        record = importlib.import_module("apps.dashboard.migrations.0002_owner_account").record_owner
        OwnerAccount.objects.all().delete()
        second = User.objects.create_superuser("second", "second@shop.test", PASSWORD)
        record(apps, None)
        self.assertFalse(OwnerAccount.objects.exists())
        second.delete()
        record(apps, None)
        self.assertEqual((OwnerAccount.objects.get().user, OwnerAccount.objects.get().email), (self.user, OLD))

    def test_recovery_command(self):
        with mock.patch("builtins.input", side_effect=lambda _: self.wrong()), self.assertRaises(CommandError):
            call_command("recover_owner_email", NEW, stdout=StringIO())
        self.assertUnchanged()
        self.later(seconds=61)
        with mock.patch("builtins.input", side_effect=lambda _: self.code()):
            call_command("recover_owner_email", NEW, stdout=StringIO())
        self.user.refresh_from_db()
        self.assertTrue(owner.is_owner(self.user))
        self.assertEqual(self.user.email, NEW)
        self.assertFalse(self.user.check_password(PASSWORD))
        self.assertEqual(self.client.get(self.home).status_code, 403)
        Client().post(reverse("customers:password_reset"), {"email": NEW})
        self.assertEqual(mail.outbox[-1].to, [NEW])
        self.assertIn("password-reset", mail.outbox[-1].body)
