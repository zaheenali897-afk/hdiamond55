"""Nobody but the owner sees anything of the admin area, its sign-in forms included."""
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import URLPattern, reverse

from apps.dashboard import urls
from apps.dashboard.models import OwnerAccount

User = get_user_model()
PASSWORD = "Str0ng-owner-pass"


def every_dashboard_address():
    values = {"int": "1", "str": "x", "slug": "x"}
    for pattern in urls.urlpatterns:
        assert isinstance(pattern, URLPattern)
        yield reverse(f"dashboard:{pattern.name}", kwargs={
            name: values[type(c).__name__.replace("Converter", "").replace("String", "str").lower()]
            for name, c in pattern.pattern.converters.items()})


class AdminAreaTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser("own@shop.test", "own@shop.test", PASSWORD)
        OwnerAccount.objects.create(user=self.owner, email=self.owner.email)
        self.customer = User.objects.create_user("c@shop.test", "c@shop.test", PASSWORD)

    def sign_in(self, name, password=PASSWORD, **data):
        return Client().post(reverse("customers:login"), {"username": name, "password": password, **data})

    def test_every_address_is_refused(self):
        customer = Client()
        customer.force_login(self.customer)
        addresses = [*every_dashboard_address(), "/dashboard/login/?next=/dashboard/", "/dashboard/password-reset/",
                     "/dashboard/nothing-here/", "/django-admin/", "/django-admin/login/", "/django-admin/auth/user/",
                     "/django-admin/nothing-here/", "/django-admin/jsi18n/"]
        self.assertGreater(len(addresses), 60)
        for client in (Client(), customer):
            for address in addresses:
                for method in (client.get, client.post):
                    response = method(address)
                    self.assertEqual(response.status_code, 403, address)
                    self.assertNotContains(response, "<form", status_code=403)
                    self.assertNotContains(response, "password", status_code=403)
        self.assertIn("no-store", response["Cache-Control"])

    def test_the_owner_signs_in_on_the_normal_page(self):
        response = self.sign_in("own@shop.test")
        self.assertRedirects(response, reverse("dashboard:home"))
        for address in ("dashboard:home", "dashboard:product_list", "dashboard:order_list", "admin:index"):
            self.assertEqual(response.client.get(reverse(address)).status_code, 200, address)
        self.assertRedirects(response.client.get("/dashboard/login/"), reverse("dashboard:home"))
        self.assertRedirects(self.sign_in("own@shop.test", next="/dashboard/orders/"), "/dashboard/orders/")
        response.client.post(reverse("dashboard:logout"))
        self.assertEqual(response.client.get(reverse("dashboard:home")).status_code, 403)

    def test_other_people_cannot_sign_in_as_the_owner(self):
        for name, password in (("stranger@x.test", PASSWORD), ("own@shop.test", "wrong")):
            response = self.sign_in(name, password)
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("_auth_user_id", response.client.session)

    def test_customers_are_unaffected(self):
        page = Client().get(reverse("customers:login"))
        self.assertNotContains(page, "dashboard")
        response = self.sign_in("c@shop.test")
        self.assertRedirects(response, reverse("customers:account"))
        self.assertNotContains(response.client.get(reverse("customers:account")), "dashboard")
        response = self.sign_in("c@shop.test", next="/dashboard/")
        self.assertEqual(response.client.get("/dashboard/").status_code, 403)
        self.assertEqual(Client().get(reverse("customers:password_reset")).status_code, 200)

    def test_registration_cannot_ask_for_admin_rights(self):
        client = Client()
        client.post(reverse("customers:register"), {
            "first_name": "A", "last_name": "B", "email": "n@shop.test", "password1": "Cust-pass-991", "password2": "Cust-pass-991",
            "is_staff": "on", "is_superuser": "on", "username": "own@shop.test"})
        user = User.objects.get(email="n@shop.test")
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertEqual(client.get("/dashboard/").status_code, 403)
