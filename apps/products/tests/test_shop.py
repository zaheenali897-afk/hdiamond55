from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.blog.models import Post
from apps.products.models import Category, DiamondShape, Product
from apps.website.models import Page

from .helpers import MediaTestMixin, make_catalogue


class ShopTests(MediaTestMixin, TestCase):
    def setUp(self):
        self.cat, self.yellow, self.rose, self.product = make_catalogue()
        self.oval = DiamondShape.objects.create(name="Oval")
        self.cheap = Product.objects.create(name="Plain Band", sku="BAND", category=Category.objects.create(name="Wedding Rings"),
                                            regular_price=Decimal("300"), stock_quantity=0, diamond_shape=self.oval)
        Product.objects.create(name="Hidden Piece", sku="HID", category=self.cat, regular_price=1, is_active=False)

    def names(self, **params):
        r = self.client.get(reverse("products:shop"), params)
        self.assertEqual(r.status_code, 200)
        return {p.name for p in r.context["products"]}

    def test_filters(self):
        self.assertEqual(self.names(), {"Amelina Solitaire Engagement Ring", "Plain Band"})
        self.assertEqual(self.names(q="band"), {"Plain Band"})
        self.assertEqual(self.names(min_price="500"), {"Amelina Solitaire Engagement Ring"})
        self.assertEqual(self.names(max_price="500"), {"Plain Band"})
        self.assertEqual(self.names(shape="oval"), {"Plain Band"})
        self.assertEqual(self.names(colour="18k-rose-gold"), {"Amelina Solitaire Engagement Ring"})
        self.assertEqual(self.names(in_stock="1"), {"Amelina Solitaire Engagement Ring"})
        self.assertEqual(self.names(min_price="abc"), {"Amelina Solitaire Engagement Ring", "Plain Band"})

    def test_category_page(self):
        r = self.client.get(reverse("products:category", args=[self.cat.slug]))
        self.assertContains(r, "Amelina")
        self.assertNotContains(r, "Plain Band")
        self.assertEqual(self.client.get("/shop/category/nope/").status_code, 404)

    def test_journal_and_pages(self):
        Post.objects.create(title="Published post", body="Hello", is_published=True)
        Post.objects.create(title="Draft post", body="Secret", is_published=False)
        r = self.client.get(reverse("blog:list"))
        self.assertContains(r, "Published post")
        self.assertNotContains(r, "Draft post")
        self.assertEqual(self.client.get("/journal/draft-post/").status_code, 404)
        Page.objects.create(title="Privacy", slug="privacy", body="## Data\n\nWe protect it.")
        self.assertContains(self.client.get("/page/privacy/"), "We protect it.")
