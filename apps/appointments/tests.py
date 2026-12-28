"""Appointment emails (in-memory mailbox only: no real email is sent)."""
import datetime
import threading
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import connection
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse

from apps.dashboard.tests.helpers import shop_staff
from apps.website.models import SiteSettings

from .models import Appointment
from .services import save_and_notify

User = get_user_model()


def next_day():
    day = datetime.date.today() + datetime.timedelta(days=3)
    return day + datetime.timedelta(days=1) if day.weekday() == 0 else day


def data(**changes):
    return {"name": "Pat", "email": "pat@test.com", "phone": "0770", "kind": "video", "date": next_day().isoformat(),
            "time": "11:30", "interest": "Wedding bands", "message": "Visit spam.example now", **changes}


class AppointmentEmailTests(TestCase):
    def setUp(self):
        SiteSettings.load()
        SiteSettings.objects.update(email="desk@shop.test")

    def book(self):
        r = self.client.post(reverse("appointments:book"), data())
        self.assertEqual(r.status_code, 302)
        return Appointment.objects.get()

    def test_request_emails_customer_and_staff(self):
        appt = self.book()
        customer, staff = mail.outbox
        self.assertEqual((customer.to, staff.to), (["pat@test.com"], ["desk@shop.test"]))
        self.assertIn("received", customer.subject)
        self.assertIn("not confirmed yet", customer.body)
        self.assertIn("11:30", customer.body)
        self.assertNotIn("spam.example", customer.body)  # the form can't be used to send strangers a text
        for text in ["Pat", "0770", "pat@test.com", "Wedding bands", "Visit spam.example now", f"{appt.date:%d %B %Y}"]:
            self.assertIn(text, staff.body)

    def test_refused_booking_sends_nothing(self):
        self.book()
        mail.outbox.clear()
        self.assertContains(self.client.post(reverse("appointments:book"), data()), "already booked")
        self.assertEqual(mail.outbox, [])

    def test_mail_failure_keeps_the_booking(self):
        with mock.patch("django.core.mail.backends.locmem.EmailBackend.send_messages", side_effect=OSError), \
                self.assertLogs("apps.website.emails", "ERROR"):
            self.book()

    def check_status_changes(self, url):
        def save(status, **changes):
            mail.outbox.clear()
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.client.post(url, data(status=status, staff_note="", **changes)).status_code, 302)
            return [(m.to, m.subject) for m in mail.outbox]
        confirmed = [(["pat@test.com"], "Your appointment is confirmed")]
        self.assertEqual(save("requested"), [])
        self.assertEqual(save("confirmed"), confirmed)
        self.assertEqual(save("confirmed"), [])                 # unchanged
        self.assertEqual(save("confirmed", phone="0999"), [])   # another field changed
        self.assertEqual(save("completed"), [])
        self.assertEqual(save("cancelled"), [])
        self.assertEqual(save("confirmed"), confirmed)          # really confirmed again

    def test_confirmation_from_dashboard(self):
        appt = self.book()
        self.client.force_login(shop_staff(User.objects.create_user("staff", password="x", is_staff=True)))
        self.check_status_changes(reverse("dashboard:resource_edit", args=["appointments", appt.pk]))

    def test_confirmation_from_django_admin(self):
        appt = self.book()
        self.client.force_login(User.objects.create_superuser("root", "r@test.com", "x"))
        self.check_status_changes(reverse("admin:appointments_appointment_change", args=[appt.pk]))


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentConfirmTests(TransactionTestCase):
    def test_two_staff_confirming_together_send_one_email(self):
        pk = Appointment.objects.create(name="P", email="p@test.com", phone="1", date=next_day(), time="10:00").pk
        copies = [Appointment.objects.get(pk=pk) for _ in range(6)]
        start = threading.Barrier(len(copies))

        def confirm(appt):
            try:
                appt.status = "confirmed"
                start.wait()
                save_and_notify(appt, appt.save)
            finally:
                connection.close()
        threads = [threading.Thread(target=confirm, args=[a]) for a in copies]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(len(mail.outbox), 1)
