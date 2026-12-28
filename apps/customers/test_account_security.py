"""One customer can't reach another's data, an email change needs proof, and public forms have limits."""
import datetime
import io
import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.appointments.models import Appointment
from apps.customers.models import Address, LoginThrottle
from apps.dashboard.tests.helpers import allow_staff
from apps.orders.models import Order
from apps.products.models import Review
from apps.products.tests.helpers import MediaTestMixin, make_catalogue
from apps.website.models import ContactMessage

User = get_user_model()
PASSWORD = "Cust-pass-991"
CHECKOUT = {"full_name": "Sam Doe", "email": "sam@test.com", "phone": "0770", "line1": "1 Street", "city": "London",
            "postcode": "EC1N 8DL", "country": "United Kingdom", "payment_method": "cod", "billing_same_as_shipping": "on"}
FAST = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])


def signed_in(user, **options):
    client = Client(**options)
    client.force_login(user)
    return client


@FAST
class EmailChangeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("old@x.test", "old@x.test", PASSWORD, first_name="Ann")
        self.client.force_login(self.user)

    def ask(self, email="new@x.test", password=PASSWORD, client=None):
        return (client or self.client).post(reverse("customers:profile"), {
            "first_name": "Bea", "last_name": "C", "email": email, "current_password": password}, follow=True)

    def link(self):
        return re.search(r"http://testserver(/\S+)", mail.outbox[-1].body).group(1)

    def address(self):
        self.user.refresh_from_db()
        return self.user.email, self.user.username

    def test_the_password_is_needed(self):
        for password in ("", "wrong"):
            self.assertContains(self.ask(password=password), "current password")
        self.assertEqual((self.address(), mail.outbox), (("old@x.test", "old@x.test"), []))

    def test_wrong_passwords_are_limited(self):
        for _ in range(5):
            self.ask(password="wrong")
        self.assertContains(self.ask(), "Too many wrong passwords")
        self.assertEqual(mail.outbox, [])

    def test_the_change(self):
        self.assertContains(self.ask(), "We sent a link to new@x.test")
        self.assertEqual(mail.outbox[0].to, ["new@x.test"])
        self.assertEqual(self.address(), ("old@x.test", "old@x.test"))  # nothing yet
        self.assertEqual(self.user.first_name, "Bea")
        link = self.link()
        self.assertContains(self.client.get(link), "new@x.test")
        self.assertEqual(self.address()[0], "old@x.test")  # looking changes nothing
        self.assertContains(self.client.post(link, follow=True), "Your account now uses new@x.test")
        self.assertEqual(self.address(), ("new@x.test", "new@x.test"))
        self.assertEqual(mail.outbox[-1].to, ["old@x.test"])
        self.assertNotIn("new@x.test", mail.outbox[-1].body)
        self.assertContains(self.client.post(link), "already used")

    def test_a_stranger_with_the_link_can_do_nothing(self):
        self.ask()
        link, other = self.link(), User.objects.create_user("o@x.test", "o@x.test", PASSWORD)
        self.assertIn(reverse("customers:login"), Client().post(link).url)
        self.assertContains(signed_in(other).post(link), "another account")
        self.assertContains(self.client.post(link[:-3] + "abc/"), "expired")
        other.refresh_from_db()
        self.assertEqual((self.address()[0], other.email), ("old@x.test", "o@x.test"))

    def test_the_link_ends_with_a_new_password_or_when_the_address_is_taken(self):
        self.ask()
        User.objects.create_user("new@x.test", "", PASSWORD)
        self.client.post(self.link())
        self.ask("free@x.test")
        self.user.set_password("Other-pass-77")
        self.user.save()
        signed_in(self.user).post(self.link())
        self.assertEqual(self.address()[0], "old@x.test")

    def test_an_address_of_somebody_else(self):
        User.objects.create_user("taken-name@x.test", "moved@x.test", PASSWORD)
        for email in ("Taken-name@x.test", "moved@x.test"):  # also the name an account signs in with
            self.assertContains(self.ask(email), "Another account already uses")

    def test_names_alone_need_no_password(self):
        self.assertContains(self.ask("OLD@x.test", ""), "Your details were updated")
        self.assertEqual((self.address()[0], self.user.first_name, mail.outbox), ("old@x.test", "Bea", []))

    def test_staff_follow_the_same_steps(self):
        allow_staff()
        staff = User.objects.create_user("st@x.test", "st@x.test", PASSWORD, is_staff=True)
        self.ask("evil@x.test", "", signed_in(staff))
        staff.refresh_from_db()
        self.assertEqual(staff.email, "st@x.test")


@FAST
class CustomerIsolationTests(MediaTestMixin, TestCase):
    def setUp(self):
        self.a, self.b = (User.objects.create_user(f"{n}@x.test", f"{n}@x.test", PASSWORD) for n in "ab")
        _, self.colour, _, self.product = make_catalogue()

    def order(self, client, **data):
        client.post(reverse("cart:add", args=[self.product.pk]), {"colour": self.colour.pk, "quantity": 1})
        client.post(reverse("orders:checkout"), {**CHECKOUT, **data})
        return Order.objects.order_by("-pk").first()

    def test_another_customers_things(self):
        order = self.order(signed_in(self.a))
        address = Address.objects.create(user=self.a, full_name="A", phone="1", line1="Secret Road", city="L", postcode="P")
        pages = [("customers:address_edit", address.pk), ("customers:address_delete", address.pk), ("customers:order_detail", order.number),
                 ("orders:invoice", order.number), ("orders:confirmation", order.number)]
        for client, codes in ((signed_in(self.b), {404, 405}), (Client(), {302, 404})):
            for name, key in pages:
                for method in (client.get, client.post):
                    response = method(reverse(name, args=[key]), {"full_name": "HACKED"})
                    self.assertIn(response.status_code, codes, name)
                    if response.status_code == 302:
                        self.assertIn(reverse("customers:login"), response.url)
        address.refresh_from_db()
        self.assertEqual((address.user, address.full_name), (self.a, "A"))
        self.assertNotContains(signed_in(self.b).get(reverse("customers:orders")), order.number)

    def test_checkout_ignores_prices_owners_and_states(self):
        order = self.order(Client(), user=self.a.pk, total="1", subtotal="1", discount="9999", unit_price="1", status="delivered",
                           payment_status="paid")
        self.assertIsNone(order.user)
        self.assertEqual((order.total, order.discount, order.status, order.payment_status), (1195, 0, "pending", "unpaid"))

    def test_public_forms_need_the_csrf_token(self):
        client = signed_in(self.a, enforce_csrf_checks=True)
        names = ["login", "logout", "register", "profile", "password", "address_add", "password_reset"]
        for address in [*(reverse(f"customers:{n}") for n in names), reverse("cart:add", args=[self.product.pk]), reverse("cart:update"),
                        reverse("orders:checkout"), reverse("wishlist:toggle", args=[self.product.pk]), reverse("appointments:book"),
                        reverse("products:add_review", args=[self.product.slug]), reverse("contact")]:
            self.assertEqual(client.post(address).status_code, 403, address)

    # ---- limits ----
    def test_orders_are_limited(self):
        self.product.stock_quantity = 50
        self.product.save()
        for _ in range(7):
            self.order(Client())
        self.assertEqual(Order.objects.count(), 5)  # one email address
        for n in range(8):
            self.order(Client(), email=f"s{n}@test.com")
        self.assertEqual(Order.objects.count(), 8)  # one connection: ten tries, two of them refused above
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 42)

    def test_password_reset_mails_are_limited_and_say_nothing(self):
        address = reverse("customers:password_reset")
        answers = {Client(REMOTE_ADDR=f"10.0.{n}.1").post(address, {"email": "A@x.test"}).url for n in range(6)}
        answers.add(Client(REMOTE_ADDR="10.9.0.1").post(address, {"email": "nobody@x.test"}).url)
        self.assertEqual((len(mail.outbox), answers), (3, {reverse("customers:password_reset_done")}))
        for n in range(12):
            response = self.client.post(address, {"email": f"n{n}@x.test"}, follow=True)
        self.assertContains(response, "Too many attempts")
        self.assertFalse([k for k in LoginThrottle.objects.values_list("key", flat=True) if "@" in k or "." in k])

    def test_sign_ups_are_limited(self):
        for n in range(17):
            response = Client().post(reverse("customers:register"), {
                "first_name": "A", "last_name": "B", "email": f"n{n}@x.test", "password1": PASSWORD, "password2": PASSWORD})
        self.assertEqual(User.objects.filter(email__startswith="n").count(), 15)
        self.assertContains(response, "Too many attempts")

    def test_bookings_are_limited(self):
        day = datetime.date.today() + datetime.timedelta(days=3)
        while day.weekday() in (0, 6):
            day += datetime.timedelta(days=1)
        page = self.client.get(reverse("appointments:book")).content.decode()
        times = list(dict.fromkeys(re.findall(r'value="(\d\d:\d\d)"', page)))
        self.assertGreaterEqual(len(times), 5)
        for time in times:
            response = self.client.post(reverse("appointments:book"), {
                "name": "P", "email": "victim@x.test", "phone": "1", "kind": "video", "date": day.isoformat(), "time": time})
        self.assertEqual(Appointment.objects.count(), 3)
        self.assertContains(response, "several requests already")

    @override_settings(IS_VERCEL=True)
    def test_contact_limit_is_per_visitor(self):
        def send(n, ip):
            Client(REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR=ip).post(reverse("contact"), {
                "name": "N", "email": "v@x.test", "subject": "s", "message": f"Hello, this is message number {n}."})
        for n in range(7):
            send(n, f"9.9.9.{n}")
        self.assertEqual(ContactMessage.objects.count(), 7)  # seven people behind one hosting proxy
        for n in range(7):
            send(n, "8.8.8.8")
        self.assertEqual(ContactMessage.objects.count(), 12)

    # ---- review photos ----
    def review(self, photo, n=0):
        Client(REMOTE_ADDR=f"10.1.{n}.1").post(reverse("products:add_review", args=[self.product.slug]), {
            "name": "N", "email": f"r{n}@x.test", "rating": 5, "title": "Lovely", "body": f"A normal review, number {n}.", "photo": photo})
        return Review.objects.filter(email=f"r{n}@x.test").first()

    def test_the_review_limit_cannot_be_dodged_with_a_made_up_address(self):
        for n in range(6):
            Client(HTTP_X_FORWARDED_FOR=f"7.7.7.{n}").post(reverse("products:add_review", args=[self.product.slug]), {
                "name": "N", "email": f"r{n}@x.test", "rating": 5, "title": "Lovely", "body": f"A normal review, number {n}."})
        self.assertEqual(Review.objects.count(), 3)

    def test_photos_lose_their_hidden_data(self):
        picture, exif = Image.new("RGB", (80, 40), "red"), Image.Exif()
        exif[0x0112], exif[0x010F] = 6, "PhoneMaker"  # on its side; phone name
        exif.get_ifd(0x8825).update({1: "N", 2: (51.0, 30.0, 0.0)})
        for n, kind in enumerate(("JPEG", "PNG", "WEBP")):
            data = io.BytesIO()
            picture.save(data, kind, exif=exif)
            self.assertIn(b"PhoneMaker", data.getvalue())
            review = self.review(SimpleUploadedFile(f"IMG_1.{kind.lower()}", data.getvalue(), f"image/{kind.lower()}"), n)
            stored = review.photo.open("rb").read()
            self.assertNotIn(b"PhoneMaker", stored)
            with Image.open(io.BytesIO(stored)) as saved:
                self.assertEqual((saved.format, saved.size, len(saved.getexif())), (kind, (40, 80), 0))
            self.assertNotIn("IMG_1", review.photo.name)  # a photo waiting for approval can't be found by its name

    def test_files_that_are_no_photos(self):
        data = io.BytesIO()
        Image.new("RGB", (9, 9)).save(data, "GIF")
        for n, content in enumerate((b"<svg xmlns='http://www.w3.org/2000/svg'><script>1</script></svg>", data.getvalue(), b"no")):
            self.assertIsNone(self.review(SimpleUploadedFile("x.jpg", content, "image/jpeg"), n))
