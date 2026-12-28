"""Dashboard › Mega menu."""
from io import BytesIO

from django.apps import apps as real_apps
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from PIL import Image

from apps.dashboard.tests.helpers import shop_staff
from apps.megamenu.default_menus import load_default_menus
from apps.megamenu.models import MegaMenu, MegaMenuColumn, MegaMenuItem
from apps.products.models import AttributeValue, Category
from apps.website.models import NavLink


def png():
    data = BytesIO()
    Image.new("RGB", (20, 20), "red").save(data, "PNG")
    return SimpleUploadedFile("gem.png", data.getvalue(), "image/png")


class MegaMenuDashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load_default_menus(real_apps.get_model)
        User = get_user_model()
        cls.staff = shop_staff(User.objects.create_user("staff", "s@test.com", "x-Pass-12345", is_staff=True))
        cls.customer = User.objects.create_user("cust", "c@test.com", "x-Pass-12345")

    def setUp(self):
        self.client.force_login(self.staff)
        self.menu = MegaMenu.objects.get(name="Engagement Rings")

    def url(self, name, *args):
        return reverse(f"dashboard:{name}", args=args)

    def values(self, response, **changes):
        form = response.context["form"]
        data = {name: form[name].value() for name in form.fields}
        data = {k: v for k, v in data.items() if v not in (None, False, "") and not hasattr(v, "url")}
        return {**data, **changes}

    def test_every_screen_opens(self):
        column = self.menu.columns.first()
        for url in [self.url("mega_menus"), self.url("mega_menu_add"), self.url("mega_menu_edit", self.menu.pk),
                    self.url("mega_column_add", self.menu.pk), self.url("mega_column_edit", self.menu.pk, column.pk),
                    self.url("mega_item_add", column.pk), self.url("mega_item_edit", column.pk, column.items.first().pk),
                    self.url("mega_delete", "menu", self.menu.pk), self.url("mega_delete", "column", column.pk)]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_staff_only_and_csrf(self):
        item = MegaMenuItem.objects.first()
        toggle = self.url("mega_toggle", "item", item.pk)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(self.url("mega_menus")).status_code, 403)
        self.assertEqual(self.client.post(toggle).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.post(toggle).status_code, 403)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.staff)
        self.assertEqual(strict.post(toggle).status_code, 403)
        item.refresh_from_db()
        self.assertTrue(item.is_active)

    def test_create_edit_and_delete_a_menu(self):
        link = NavLink.objects.get(label="Our Workshop")
        self.client.post(self.url("mega_menu_add"), {"name": "Workshop", "nav_link": link.pk, "is_active": "on"})
        menu = MegaMenu.objects.get(name="Workshop")
        self.client.post(self.url("mega_column_add", menu.pk), {
            "kind": "links", "heading": "Visit us", "width": 30, "pictures_per_row": 5, "picture_size": 46,
            "image_position": "center", "is_active": "on"})
        column = menu.columns.get()
        response = self.client.post(self.url("mega_item_add", column.pk), {
            "title": "Our story", "column": column.pk, "destination": "page", "built_in_page": "about", "icon": "star",
            "open_in_new_tab": "on", "is_active": "on"})
        self.assertRedirects(response, self.url("mega_menu_edit", menu.pk) + f"#column-{column.pk}", fetch_redirect_response=False)
        self.assertContains(self.client.get("/faqs/"), 'href="/about/" target="_blank"')
        self.client.post(self.url("mega_menu_edit", menu.pk), {"name": "Renamed", "nav_link": ""})
        self.assertNotContains(self.client.get("/faqs/"), "Our story")
        self.client.post(self.url("mega_delete", "menu", menu.pk))
        self.assertFalse(MegaMenuColumn.objects.filter(pk=column.pk).exists())
        self.assertTrue(NavLink.objects.filter(pk=link.pk).exists())

    def test_product_item_gets_its_own_page_and_uploaded_picture(self):
        column = self.menu.columns.get(heading="By shape")
        shape = AttributeValue.objects.get(attribute__is_diamond_shape=True, value="Oval")
        self.client.post(self.url("mega_item_add", column.pk), {
            "title": "Oval sale", "column": column.pk, "destination": "products", "shape": shape.pk, "label": "sale",
            "category": Category.objects.get(slug="engagement-rings").pk, "image": png(), "is_active": "on"})
        item = MegaMenuItem.objects.get(title="Oval sale")
        self.assertEqual((item.url, item.sort_order), ("/collection/oval-sale/", 10))
        self.assertTrue(item.image.name.startswith("megamenu/"))
        self.assertContains(self.client.get("/faqs/"), item.image.url)
        self.assertEqual(self.client.get(item.url).context["filters"]["label"], "sale")

    def test_invalid_entries_are_refused(self):
        column = self.menu.columns.first()
        base = {"title": "Bad", "column": column.pk, "is_active": "on"}
        for extra in [{"destination": "url", "custom_url": "javascript:alert(1)"}, {"destination": "url"},
                      {"destination": "page"}, {"destination": "products", "library_image": "../settings.py"},
                      {"destination": "products", "image": SimpleUploadedFile("x.png", b"<svg onload=alert(1)>", "image/png")},
                      {"destination": "products", "shape": AttributeValue.objects.get(value="Ruby").pk},
                      {"destination": "products", "column": MegaMenuColumn.objects.exclude(menu=self.menu).first().pk}]:
            self.assertEqual(self.client.post(self.url("mega_item_add", column.pk), {**base, **extra}).status_code, 200, extra)
        self.assertFalse(MegaMenuItem.objects.filter(title="Bad").exists())
        self.client.post(self.url("resource_add", "links"), {"location": "header", "label": "Bad", "url": "javascript:x"})
        self.assertFalse(NavLink.objects.filter(label="Bad").exists())

    def test_promotion_is_editable(self):
        promo = self.menu.columns.get(kind="promo")
        url = self.url("mega_column_edit", self.menu.pk, promo.pk)
        data = self.values(self.client.get(url), promo_text="Made in", promo_highlight="London", button_label="See them",
                           button_url="/shop/", image=png(), is_active="on")
        self.client.post(url, data)
        promo.refresh_from_db()
        html = self.client.get("/faqs/").content.decode()
        for text in ["Made in", "<em>London</em>", "See them", promo.image.url]:
            self.assertIn(text, html)

    def test_move_drag_and_toggle(self):
        column = self.menu.columns.get(heading="By style")
        pks = list(column.items.values_list("pk", flat=True))
        self.client.post(self.url("mega_move", "item", pks[1], "up"))
        self.assertEqual(list(column.items.values_list("pk", flat=True))[:2], [pks[1], pks[0]])
        order = list(reversed(pks))
        response = self.client.post(self.url("mega_order", "item"), {"order": ",".join(map(str, order))})
        self.assertEqual(response.json(), {"ok": True})
        self.assertEqual(list(column.items.values_list("pk", flat=True)), order)
        other = MegaMenuItem.objects.exclude(column=column).first().pk
        for bad in ["", "x", f"{pks[0]}", f"{','.join(map(str, pks))},{other}"]:
            self.assertEqual(self.client.post(self.url("mega_order", "item"), {"order": bad}).status_code, 400, bad)
        links = list(NavLink.objects.filter(location="header").values_list("pk", flat=True))
        self.client.post(self.url("mega_order", "link"), {"order": ",".join(map(str, links[::-1]))})
        self.assertEqual(list(NavLink.objects.filter(location="header").values_list("pk", flat=True)), links[::-1])
        for kind, obj in [("menu", self.menu), ("column", column), ("item", column.items.first())]:
            self.client.post(self.url("mega_toggle", kind, obj.pk))
            obj.refresh_from_db()
            self.assertFalse(obj.is_active)

    def test_footer_links_cannot_be_changed_here(self):
        footer = NavLink.objects.create(location="footer_1", label="F", url="/faqs/")
        self.assertEqual(self.client.post(self.url("mega_toggle", "link", footer.pk)).status_code, 404)
        self.assertEqual(self.client.post(self.url("mega_delete", "link", footer.pk)).status_code, 404)
