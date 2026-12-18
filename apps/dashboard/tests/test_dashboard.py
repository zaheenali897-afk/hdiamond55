from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.products.models import Category, MetalColour, Product, ProductImage, RingSize
from apps.products.tests.helpers import MediaTestMixin, make_catalogue, make_image

User = get_user_model()


class PermissionTests(TestCase):
    def test_anonymous_redirected_to_login(self):
        r = self.client.get(reverse("dashboard:product_list"))
        self.assertRedirects(r, f"{reverse('dashboard:login')}?next={reverse('dashboard:product_list')}")

    def test_customer_gets_403(self):
        self.client.force_login(User.objects.create_user("shopper", password="x-Pass-12345"))
        for url in ["/dashboard/", "/dashboard/orders/", "/dashboard/customers/", "/dashboard/website/settings/",
                    "/dashboard/manage/coupons/"]:
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_staff_login_flow(self):
        User.objects.create_user("admin1", password="x-Pass-12345", is_staff=True)
        r = self.client.post(reverse("dashboard:login"), {"username": "admin1", "password": "x-Pass-12345"})
        self.assertRedirects(r, reverse("dashboard:home"))


class ProductManagementTests(MediaTestMixin, TestCase):
    def setUp(self):
        self.staff = User.objects.create_user("staff", password="x-Pass-12345", is_staff=True)
        self.client.force_login(self.staff)
        self.cat, self.yellow, self.rose, self.product = make_catalogue()
        self.size = RingSize.objects.create(name="J")

    def payload(self, **overrides):
        data = {
            "name": "Valeria Oval Solitaire", "slug": "", "sku": "val-oval", "product_type": "simple", "category": self.cat.pk,
            "short_description": "Oval solitaire", "description": "", "regular_price": "1595.00",
            "sale_price": "", "price_prefix": "from", "metal_type": "18k_gold", "material": "",
            "metal_colours": [self.yellow.pk, self.rose.pk], "default_colour": self.yellow.pk,
            "ring_sizes": [self.size.pk], "diamond_shape": "", "delivery_time": "3–4 weeks",
            "stock_quantity": "2", "is_active": "on", "is_featured": "on",
            "gallery_colour": self.rose.pk,
            "images-TOTAL_FORMS": "0", "images-INITIAL_FORMS": "0",
            "images-MIN_NUM_FORMS": "0", "images-MAX_NUM_FORMS": "1000",
        }
        data.update(overrides)
        return data

    def test_all_pages_load(self):
        for name, args in [
            ("home", []), ("product_list", []), ("product_add", []), ("product_edit", [self.product.pk]),
            ("product_delete", [self.product.pk]), ("order_list", []), ("customer_list", []),
            ("site_settings", []), ("homepage", []),
            ("resource_edit", ["categories", self.cat.pk]), ("resource_edit", ["colours", self.yellow.pk]),
            ("resource_delete", ["sizes", self.size.pk]),
        ]:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(f"dashboard:{name}", args=args)).status_code, 200)

    def test_unknown_attribute_type_404(self):
        self.assertEqual(self.client.get("/dashboard/manage/bogus/").status_code, 404)

    def test_every_resource_list_and_add_page_loads(self):
        from apps.dashboard.resources import RESOURCES
        for r in RESOURCES:
            with self.subTest(resource=r.slug):
                self.assertEqual(self.client.get(reverse("dashboard:resource_list", args=[r.slug])).status_code, 200)
                self.assertEqual(self.client.get(reverse("dashboard:resource_list", args=[r.slug]), {"q": "x"}).status_code, 200)
                expected = 200 if r.can_add else 404
                self.assertEqual(self.client.get(reverse("dashboard:resource_add", args=[r.slug])).status_code, expected)

    def test_create_product_with_multiple_images(self):
        data = self.payload(gallery_upload=[make_image("a.jpg"), make_image("b.jpg"), make_image("c.jpg")])
        r = self.client.post(reverse("dashboard:product_add"), data)
        self.assertRedirects(r, reverse("dashboard:product_list"))
        p = Product.objects.get(sku="VAL-OVAL")
        self.assertEqual(p.images.count(), 3)
        self.assertTrue(all(i.metal_colour == self.rose for i in p.images.all()))
        self.assertEqual(list(p.images.values_list("sort_order", flat=True)), [1, 2, 3])
        self.assertEqual(set(p.metal_colours.all()), {self.yellow, self.rose})
        self.assertTrue(p.is_featured)

    def test_edit_updates_price_and_deletes_image(self):
        img = ProductImage.objects.create(product=self.product, metal_colour=self.yellow, image=make_image("old.jpg"))
        data = self.payload(
            name=self.product.name, sku=self.product.sku, regular_price="1295.00",
            **{"images-TOTAL_FORMS": "1", "images-INITIAL_FORMS": "1", "images-0-id": img.pk,
               "images-0-product": self.product.pk, "images-0-metal_colour": self.yellow.pk,
               "images-0-alt_text": "x", "images-0-sort_order": "0", "images-0-DELETE": "on"},
        )
        r = self.client.post(reverse("dashboard:product_edit", args=[self.product.pk]), data)
        self.assertRedirects(r, reverse("dashboard:product_list"))
        self.product.refresh_from_db()
        self.assertEqual(str(self.product.regular_price), "1295.00")
        self.assertEqual(self.product.images.count(), 0)

    def test_validation_errors_shown(self):
        r = self.client.post(reverse("dashboard:product_add"), self.payload(sku="005-ROUND", sale_price="2000"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Sale price must be lower")
        self.assertContains(r, "already exists")

    def test_default_colour_must_be_selected(self):
        r = self.client.post(reverse("dashboard:product_add"), self.payload(metal_colours=[self.rose.pk]))
        self.assertContains(r, "default colour must be one of")

    def test_non_image_upload_rejected(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        bad = SimpleUploadedFile("evil.jpg", b"not an image", content_type="image/jpeg")
        r = self.client.post(reverse("dashboard:product_add"), self.payload(gallery_upload=[bad]))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Product.objects.filter(sku="VAL-OVAL").exists())

    def test_search_and_filters(self):
        url = reverse("dashboard:product_list")
        self.assertContains(self.client.get(url, {"q": "amelina"}), "005-ROUND")
        self.assertNotContains(self.client.get(url, {"q": "zzz"}), "005-ROUND")
        self.assertNotContains(self.client.get(url, {"stock": "out"}), "005-ROUND")
        self.assertContains(self.client.get(url, {"stock": "in", "category": self.cat.pk, "sort": "price_high"}), "005-ROUND")

    def test_toggle_active(self):
        self.client.post(reverse("dashboard:product_toggle", args=[self.product.pk, "is_active"]))
        self.product.refresh_from_db()
        self.assertFalse(self.product.is_active)
        r = self.client.post(reverse("dashboard:product_toggle", args=[self.product.pk, "price"]))
        self.assertEqual(r.status_code, 404)

    def test_toggle_requires_post(self):
        r = self.client.get(reverse("dashboard:product_toggle", args=[self.product.pk, "is_active"]))
        self.assertEqual(r.status_code, 405)

    def test_delete_product_removes_images(self):
        img = ProductImage.objects.create(product=self.product, image=make_image("del.jpg"))
        storage, name = img.image.storage, img.image.name
        self.client.post(reverse("dashboard:product_delete", args=[self.product.pk]))
        self.assertFalse(Product.objects.filter(pk=self.product.pk).exists())
        self.assertFalse(storage.exists(name))

    def test_category_with_products_cannot_be_deleted(self):
        r = self.client.post(reverse("dashboard:resource_delete", args=["categories", self.cat.pk]), follow=True)
        self.assertTrue(Category.objects.filter(pk=self.cat.pk).exists())
        self.assertContains(r, "still in use")

    def test_category_and_attribute_crud(self):
        self.client.post(reverse("dashboard:resource_add", args=["categories"]), {"name": "Pendants", "sort_order": 1, "is_active": "on"})
        self.assertTrue(Category.objects.filter(slug="pendants").exists())
        self.client.post(reverse("dashboard:resource_add", args=["colours"]),
                         {"name": "Platinum", "sort_order": 3, "is_active": "on", "hex_code": "#E5E4E2"})
        self.assertTrue(MetalColour.objects.filter(slug="platinum").exists())
        self.client.post(reverse("dashboard:resource_delete", args=["sizes", self.size.pk]))
        self.assertFalse(RingSize.objects.filter(pk=self.size.pk).exists())
