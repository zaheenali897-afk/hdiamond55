import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.dashboard.tests.helpers import shop_staff
from apps.products.models import ProductImage

from .helpers import MediaTestMixin, make_catalogue, make_image


class ProductPageTests(MediaTestMixin, TestCase):
    def setUp(self):
        self.cat, self.yellow, self.rose, self.product = make_catalogue()
        self.y1 = ProductImage.objects.create(product=self.product, metal_colour=self.yellow, image=make_image("y1.jpg"))
        self.r1 = ProductImage.objects.create(product=self.product, metal_colour=self.rose, image=make_image("r1.jpg"))

    def test_detail_page_shows_database_content(self):
        r = self.client.get(self.product.get_absolute_url())
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Amelina Solitaire Engagement Ring")
        self.assertContains(r, "£1,195")
        self.assertContains(r, "005-ROUND")
        self.assertContains(r, 'data-colour-key="18k rose gold"')
        self.assertContains(r, "pdp-swatch is-selected")

    def test_gallery_json_has_images_per_colour(self):
        r = self.client.get(self.product.get_absolute_url())
        data = json.loads(json.dumps(r.context["media"]))
        self.assertEqual([i["src"] for i in data["colours"]["18k yellow gold"]], [self.y1.image.url])
        self.assertEqual([i["src"] for i in data["colours"]["18k rose gold"]], [self.r1.image.url])
        self.assertContains(r, 'id="pdp-media"')

    def test_price_change_shows_on_website(self):
        self.product.regular_price = 1450
        self.product.save()
        self.assertContains(self.client.get(self.product.get_absolute_url()), "£1,450")

    def test_hidden_product_404_for_public_but_visible_for_staff(self):
        self.product.is_active = False
        self.product.save()
        self.assertEqual(self.client.get(self.product.get_absolute_url()).status_code, 404)
        staff = shop_staff(get_user_model().objects.create_user("staff", password="x-Pass-12345", is_staff=True))
        self.client.force_login(staff)
        self.assertContains(self.client.get(self.product.get_absolute_url()), "Staff preview")

    def test_homepage_lists_featured_products(self):
        r = self.client.get(reverse("home"))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, self.product.get_absolute_url())
        self.product.is_featured = True
        self.product.save()
        self.assertContains(self.client.get(reverse("home")), self.product.get_absolute_url())
