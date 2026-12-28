"""Customers, limited staff and the owner stay apart: every rule is checked on the server, on the real addresses."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.dashboard import permissions, urls
from apps.dashboard.models import OwnerAccount
from apps.dashboard.resources import REGISTRY
from apps.dashboard.tests.helpers import allow_staff
from apps.orders.models import Coupon, Order
from apps.products.models import Product, Review
from apps.products.tests.helpers import MediaTestMixin, make_catalogue

User = get_user_model()
PASSWORD = "x-Pass-12345"


def signed_in(user, **options):
    client = Client(**options)
    client.force_login(user)
    return client


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class StaffPermissionTests(MediaTestMixin, TestCase):
    def setUp(self):
        allow_staff()
        self.owner = OwnerAccount.objects.get().user
        self.customer = User.objects.create_user("c@shop.test", "c@shop.test", PASSWORD)
        *_, self.product = make_catalogue()
        self.order = Order.objects.create(user=self.customer, full_name="Cleo Secret", email="c@shop.test", phone="1", line1="1 Road",
                                          city="London", postcode="E1", country="UK", total=1195, payment_method="cod")

    def staff(self, *codenames, name="staff"):
        user = User.objects.create_user(name, f"{name}@shop.test", PASSWORD, is_staff=True)
        user.user_permissions.set(Permission.objects.filter(codename__in=codenames))
        self.assertEqual(user.user_permissions.count(), len(codenames))
        return user

    def addresses(self):
        for pattern in urls.urlpatterns:
            names = pattern.pattern.converters
            values = {"int": 1, "str": "x", "slug": "coupons"}
            kwargs = {n: values[type(c).__name__.replace("Converter", "").lower().replace("string", "str")] for n, c in names.items()}
            if "kind" in kwargs:
                kwargs["kind"] = "item"
            if "product_pk" in kwargs:
                kwargs["product_pk"] = self.product.pk
            yield pattern.name, reverse(f"dashboard:{pattern.name}", kwargs=kwargs)

    # ---- the rules themselves ----
    def test_every_page_has_a_rule(self):
        known = {*permissions.RULES, *permissions.BY_REQUEST, *permissions.EVERY_STAFF_ACCOUNT, *permissions.OWNER_ONLY}
        self.assertEqual({p.name for p in urls.urlpatterns} - {"login", "logout"}, known)

    def test_every_permission_exists(self):
        real = {f"{a}.{c}" for a, c in Permission.objects.values_list("content_type__app_label", "codename")}
        used = {p for rule in permissions.RULES.values() for p in rule} | {p for ps in permissions.ORDER_ACTIONS.values() for p in ps}
        used |= {model.format(a) for model in permissions.MEGA_MODELS.values() for a in ("change", "delete")}
        used |= {p for slug in REGISTRY for name in permissions.RESOURCE_ACTIONS
                 for p in permissions._by_request(name, {"resource": slug}, False, {})}
        for name, data in (("order_detail", {}), ("message_detail", {"action": "delete"}), ("message_detail", {}),
                           ("product_bulk", {"action": "delete"}), ("home_media", {"delete": "1"})):
            used |= set(permissions._by_request(name, {}, True, data))
        self.assertEqual(used - real, set())

    def test_a_page_without_a_rule_is_refused(self):
        everything = self.staff()
        everything.user_permissions.set(Permission.objects.all())
        self.assertFalse(permissions.allowed(User.objects.get(pk=everything.pk), "a_new_page"))
        self.assertTrue(permissions.allowed(self.owner, "a_new_page"))

    # ---- staff ----
    def test_staff_without_permissions_can_do_nothing(self):
        client, checked = signed_in(self.staff()), 0
        for name, address in self.addresses():
            if name in ("login", "logout", *permissions.EVERY_STAFF_ACCOUNT):
                continue
            for method in (client.get, client.post):
                self.assertEqual(method(address).status_code, 403, name)
                checked += 1
        self.assertGreater(checked, 160)
        home = client.get(reverse("dashboard:home"))
        self.assertEqual(home.status_code, 200)
        for text in ("Cleo Secret", "1,195", "Customers", "Best sellers", "Recent orders", reverse("dashboard:order_list")):
            self.assertNotContains(home, text)
        self.assertEqual(client.get(reverse("dashboard:password")).status_code, 200)
        self.assertEqual(client.get(reverse("orders:invoice", args=[self.order.number])).status_code, 404)

    def test_nothing_changes_when_staff_are_refused(self):
        client = signed_in(self.staff("view_order", "view_product", "view_review", "view_user"))
        page = reverse("dashboard:order_detail", args=[self.order.pk])
        review = Review.objects.create(product=self.product, name="A", title="t", body="b", rating=5)
        self.assertContains(client.get(page), "Cleo Secret")
        for data in ({"action": "payment", "payment-status": "succeeded", "payment-amount": "1"}, {"action": "cancel"},
                     {"action": "status", "status": "delivered"}, {"action": "refund"}, {"action": "note", "note-text": "x"}, {}):
            self.assertEqual(client.post(page, data).status_code, 403, data)
        for address in (reverse("dashboard:product_delete", args=[self.product.pk]), reverse("dashboard:product_edit", args=[self.product.pk]),
                        reverse("dashboard:product_toggle", args=[self.product.pk, "is_active"]),
                        reverse("dashboard:review_status", args=[review.pk, "approved"]),
                        reverse("dashboard:customer_detail", args=[self.customer.pk]),
                        reverse("dashboard:customer_edit", args=[self.customer.pk])):
            self.assertEqual(client.post(address).status_code, 403, address)
        self.order.refresh_from_db()
        review.refresh_from_db()
        self.assertEqual((self.order.status, self.order.payment_status, review.status), ("pending", "unpaid", "pending"))
        self.assertTrue(Product.objects.filter(pk=self.product.pk, is_active=True).exists())
        self.assertFalse(self.order.payments.exists() or self.order.notes.exists())

    def test_a_permission_opens_only_its_own_pages(self):
        client = signed_in(self.staff("change_product"))
        self.assertEqual(client.get(reverse("dashboard:product_list")).status_code, 200)  # “change” includes looking
        self.assertEqual(client.get(reverse("dashboard:product_edit", args=[self.product.pk])).status_code, 200)
        bulk = reverse("dashboard:product_bulk")
        for data in ({"action": "delete"}, {"action": "", "action2": "delete"}):
            self.assertEqual(client.post(bulk, {**data, "ids": self.product.pk}).status_code, 403)
        self.assertEqual(client.post(bulk, {"action": "draft", "ids": self.product.pk}).status_code, 302)
        self.assertFalse(Product.objects.get(pk=self.product.pk).is_active)
        for name in ("product_add", "order_list", "customer_list", "site_settings", "message_list", "css_list", "theme", "owner_email"):
            self.assertEqual(client.get(reverse(f"dashboard:{name}")).status_code, 403, name)
        menu = client.get(reverse("dashboard:home"))
        self.assertContains(menu, reverse("dashboard:product_list"))
        self.assertNotContains(menu, reverse("dashboard:customer_list"))

    def test_order_work_with_the_right_permissions(self):
        client = signed_in(self.staff("change_order", "add_payment"))
        page = reverse("dashboard:order_detail", args=[self.order.pk])
        self.assertEqual(client.post(page, {"action": "payment", "payment-status": "succeeded", "payment-amount": "1195"}).status_code, 302)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, "paid")
        self.assertEqual(client.post(page, {"action": "refund"}).status_code, 403)
        self.assertEqual(client.get(reverse("orders:invoice", args=[self.order.number])).status_code, 200)

    def test_shared_tables_follow_their_own_permission(self):
        client = signed_in(self.staff("view_coupon", "change_faq"))
        coupon = Coupon.objects.create(code="TEN", value=10)
        listing = reverse("dashboard:resource_list", args=["coupons"])
        self.assertEqual(client.get(listing).status_code, 200)
        for name, extra in (("resource_add", []), ("resource_edit", [coupon.pk]), ("resource_delete", [coupon.pk])):
            address = reverse(f"dashboard:{name}", args=["coupons", *extra])
            self.assertEqual(client.get(address).status_code, 403, name)
            self.assertEqual(client.post(address, {"code": "FREE", "value": 100}).status_code, 403, name)
        self.assertEqual(list(Coupon.objects.values_list("code", flat=True)), ["TEN"])
        self.assertEqual(client.get(reverse("dashboard:resource_list", args=["faqs"])).status_code, 200)
        self.assertEqual(client.get(reverse("dashboard:resource_list", args=["appointments"])).status_code, 403)

    def test_customer_page_leaves_out_what_staff_may_not_see(self):
        page = reverse("dashboard:customer_detail", args=[self.customer.pk])
        limited = signed_in(self.staff("view_user")).get(page)
        for text in (self.order.number, "Total spent", "1,195", "Appointments"):
            self.assertNotContains(limited, text)
        self.assertContains(signed_in(self.staff("view_user", "view_order", name="two")).get(page), self.order.number)

    # ---- nobody promotes anybody ----
    def test_only_the_owner_manages_staff_accounts(self):
        strong = self.staff("process_refund", name="strong")
        weak = self.staff("change_user", "view_user", "delete_user", "change_group", "view_group", "add_group")
        client = signed_in(weak)
        new = {"password1": "Taken-over-55", "password2": "Taken-over-55", "usable_password": "true"}
        for user in (self.owner, strong, weak):
            for address in (reverse("admin:auth_user_password_change", args=[user.pk]), reverse("admin:auth_user_delete", args=[user.pk])):
                self.assertEqual(client.post(address, new).status_code, 403, address)
            client.post(reverse("admin:auth_user_change", args=[user.pk]), {"username": "x", "email": "x@x.test", "is_superuser": "on"})
            user.refresh_from_db()
            self.assertTrue(user.check_password(PASSWORD))
            self.assertNotEqual(user.username, "x")
        self.assertFalse(User.objects.get(pk=weak.pk).is_superuser)
        group = Group.objects.create(name="g")
        for address in ("/django-admin/auth/group/", "/django-admin/auth/group/add/", f"/django-admin/auth/group/{group.pk}/change/"):
            self.assertEqual(client.get(address).status_code, 403, address)
        owner = signed_in(self.owner)
        self.assertEqual(owner.get("/django-admin/auth/group/").status_code, 200)
        self.assertEqual(owner.post(reverse("admin:auth_user_password_change", args=[strong.pk]), new).status_code, 302)

    def test_customers_and_forms_cannot_change_roles(self):
        client = signed_in(self.customer)
        roles = {"is_staff": "on", "is_superuser": "on", "groups": "1", "user_permissions": "1"}
        client.post(reverse("customers:profile"), {"first_name": "C", "last_name": "D", "email": "c@shop.test", **roles})
        client.post(reverse("admin:auth_user_change", args=[self.customer.pk]), roles)
        signed_in(self.staff("change_user")).post(reverse("dashboard:customer_edit", args=[self.customer.pk]), {
            "first_name": "C", "last_name": "D", "email": "c@shop.test", "is_active": "on", **roles})
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.first_name, "C")
        self.assertFalse(self.customer.is_staff or self.customer.is_superuser or self.customer.user_permissions.exists())

    def test_without_a_recorded_owner_staff_stay_out(self):
        staff = self.staff("view_order")
        OwnerAccount.objects.all().delete()
        self.assertEqual(signed_in(staff).get(reverse("dashboard:home")).status_code, 403)
        self.assertEqual(signed_in(self.owner).get(reverse("dashboard:home")).status_code, 200)

    # ---- requests from elsewhere, sessions, headers ----
    def test_every_dashboard_form_needs_the_csrf_token(self):
        client = signed_in(self.owner, enforce_csrf_checks=True)
        for name, address in self.addresses():
            self.assertContains(client.post(address), "this form was not sent", status_code=403, msg_prefix=name)

    def test_admin_sessions_are_short_and_customer_sessions_are_not(self):
        client = signed_in(self.owner)
        client.get(reverse("dashboard:home"))
        self.assertEqual(client.session.get_expiry_age(), 8 * 60 * 60)
        client = Client()
        client.post(reverse("customers:login") + "?next=/", {"username": "the-owner", "password": PASSWORD})
        self.assertEqual(client.session.get_expiry_age(), 8 * 60 * 60)  # also when the dashboard wasn't opened yet
        client = Client()
        client.post(reverse("customers:login"), {"username": "c@shop.test", "password": PASSWORD})
        self.assertGreater(client.session.get_expiry_age(), 13 * 24 * 60 * 60)

    def test_content_security_policy_only_reports(self):
        response = Client().get("/")
        self.assertIn("object-src 'none'", response["Content-Security-Policy-Report-Only"])
        self.assertNotIn("Content-Security-Policy", response)
