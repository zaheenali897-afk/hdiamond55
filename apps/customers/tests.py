import datetime

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.appointments.models import Appointment
from apps.products.models import Review
from apps.products.tests.helpers import MediaTestMixin, make_catalogue

User = get_user_model()


class AccountTests(TestCase):
    def test_register_login_logout(self):
        r = self.client.post(reverse("customers:register"), {
            "first_name": "Ana", "last_name": "Lee", "email": "Ana@Test.com",
            "password1": "Very-Strong-9988", "password2": "Very-Strong-9988"})
        self.assertRedirects(r, reverse("customers:account"))
        self.assertContains(self.client.get(reverse("customers:account")), "Hello, Ana")
        self.client.post(reverse("customers:logout"))
        r = self.client.post(reverse("customers:login"), {"username": "ANA@test.com", "password": "Very-Strong-9988"})
        self.assertRedirects(r, reverse("customers:account"))

    def test_duplicate_email_rejected(self):
        User.objects.create_user("x@test.com", "x@test.com", "pw-Long-1234")
        r = self.client.post(reverse("customers:register"), {"first_name": "A", "last_name": "B", "email": "x@test.com",
                                                             "password1": "Very-Strong-9988", "password2": "Very-Strong-9988"})
        self.assertContains(r, "already exists")

    def test_account_pages_require_login(self):
        for name in ["account", "profile", "addresses", "orders", "password"]:
            r = self.client.get(reverse(f"customers:{name}"))
            self.assertEqual(r.status_code, 302, name)

    def test_addresses_crud_and_default(self):
        u = User.objects.create_user("u@test.com", "u@test.com", "pw-Long-1234")
        self.client.force_login(u)
        data = {"full_name": "U", "phone": "1", "line1": "A", "city": "L", "postcode": "P", "country": "UK"}
        self.client.post(reverse("customers:address_add"), data)
        self.client.post(reverse("customers:address_add"), {**data, "line1": "B", "is_default": "on"})
        self.assertEqual(u.addresses.get(is_default=True).line1, "B")
        other = User.objects.create_user("o@test.com", "o@test.com", "pw-Long-1234")
        foreign = other.addresses.create(**data)
        self.assertEqual(self.client.get(reverse("customers:address_edit", args=[foreign.pk])).status_code, 404)
        self.client.post(reverse("customers:address_delete", args=[u.addresses.get(is_default=True).pk]))
        self.assertTrue(u.addresses.get().is_default)


class WishlistReviewAppointmentTests(MediaTestMixin, TestCase):
    def setUp(self):
        self.cat, self.yellow, self.rose, self.product = make_catalogue()
        self.user = User.objects.create_user("w@test.com", "w@test.com", "pw-Long-1234", first_name="Wen")

    def test_wishlist_toggle(self):
        url = reverse("wishlist:toggle", args=[self.product.pk])
        self.assertEqual(self.client.post(url).status_code, 302)  # to login
        self.client.force_login(self.user)
        self.client.post(url)
        self.assertContains(self.client.get(reverse("wishlist:list")), self.product.name)
        self.assertContains(self.client.get(self.product.get_absolute_url()), "Saved to wishlist")
        self.client.post(url)
        self.assertFalse(self.user.wishlist.exists())

    def test_review_needs_approval(self):
        self.client.force_login(self.user)
        self.client.post(reverse("products:add_review", args=[self.product.slug]),
                         {"rating": 5, "title": "Stunning", "body": "Love it, beautifully made."})
        self.assertEqual(Review.objects.get().status, Review.Status.PENDING)
        self.assertNotContains(self.client.get(self.product.get_absolute_url()), "Stunning")
        Review.objects.update(status=Review.Status.APPROVED)
        self.assertContains(self.client.get(self.product.get_absolute_url()), "Stunning")
        self.client.post(reverse("products:add_review", args=[self.product.slug]),
                         {"rating": 1, "title": "Again", "body": "A second review attempt."})
        self.assertEqual(Review.objects.count(), 1)

    def test_appointment_booking_rules(self):
        day = datetime.date.today() + datetime.timedelta(days=3)
        if day.weekday() == 0:
            day += datetime.timedelta(days=1)
        data = {"name": "Pat", "email": "p@test.com", "phone": "1", "kind": "video", "date": day.isoformat(), "time": "11:30"}
        r = self.client.post(reverse("appointments:book"), data, follow=True)
        self.assertContains(r, "received your request")
        r = self.client.post(reverse("appointments:book"), data)
        self.assertContains(r, "already booked")
        r = self.client.post(reverse("appointments:book"), {**data, "date": datetime.date.today().isoformat()})
        self.assertContains(r, "from tomorrow")
        self.assertEqual(Appointment.objects.count(), 1)
