"""WooCommerce-style admin screens: optional SKU, Publish / Save draft, attribute visibility (also on simple
products), product table bulk actions and columns, variation gallery order / primary photo, gallery photo replace."""
import os
from decimal import Decimal

from django.conf import settings
from django.urls import reverse

from apps.products.models import Attribute, Product, ProductImage, ProductVariation, Review, VariationImage

from .test_woocommerce_upgrade import FORMSETS, Base, jpg


class EditorTests(Base):
    def simple(self, **extra):
        data = dict(FORMSETS, name="Plain Court Band", sku="", category=self.category.pk, product_type="simple",
                    regular_price="450", price_prefix="", metal_type="18k_gold", stock_quantity="0", is_active="on")
        data.update(extra)
        return data

    def test_sku_is_optional_and_made_unique_from_the_name(self):
        self.client.post(reverse("dashboard:product_add"), self.simple())
        self.client.post(reverse("dashboard:product_add"), self.simple())
        self.assertEqual(sorted(Product.objects.values_list("sku", flat=True)), ["PLAIN-COURT-BAND", "PLAIN-COURT-BAND-2"])

    def test_publish_shows_the_product_and_stays_on_the_editor(self):
        r = self.client.post(reverse("dashboard:product_add"), self.simple(is_active="", publish="1"))
        product = Product.objects.get()
        self.assertTrue(product.is_active)
        self.assertRedirects(r, reverse("dashboard:product_edit", args=[product.pk]), fetch_redirect_response=False)
        page = self.client.get(reverse("dashboard:product_edit", args=[product.pk]))
        self.assertContains(page, "Product data —")
        self.assertContains(page, ">Update</button>")
        self.assertNotContains(page, "{#")  # no template comment leaks onto the page

    def test_attribute_visibility_on_a_simple_product(self):
        purity = Attribute.objects.create(name="Gold Purity", display=Attribute.Display.BUTTONS)
        k18 = purity.values.create(value="18K")
        visible = self.simple(variation_values=[k18.pk], attr_visibility="1", visible_attr=[purity.pk])
        self.client.post(reverse("dashboard:product_add"), visible)
        product = Product.objects.get()
        self.assertFalse(product.variation_attributes.exists())  # simple: information only
        self.client.logout()
        self.assertContains(self.client.get(product.get_absolute_url()), "<dt>Gold Purity</dt>", html=False)
        self.client.force_login(self.owner)
        hidden = self.simple(sku=product.sku, variation_values=[k18.pk], attr_visibility="1")  # box unticked
        self.client.post(reverse("dashboard:product_edit", args=[product.pk]), hidden)
        self.assertIn(purity, product.hidden_attributes.all())
        self.client.logout()
        self.assertNotContains(self.client.get(product.get_absolute_url()), "<dt>Gold Purity</dt>", html=False)


class ProductTableTests(Base):
    def setUp(self):
        super().setUp()
        self.a = Product.objects.create(name="Alpha", sku="A1", category=self.category, regular_price=100, is_active=False)
        self.b = Product.objects.create(name="Beta", sku="B1", category=self.category, regular_price=200, brand="H Diamond")

    def bulk(self, action, *products):
        return self.client.post(reverse("dashboard:product_bulk"),
                                {"action": action, "ids": [p.pk for p in products], "next": "/dashboard/products/"})

    def test_publish_draft_and_featured(self):
        self.bulk("publish", self.a, self.b)
        self.assertEqual(Product.objects.filter(is_active=True).count(), 2)
        self.bulk("draft", self.b)
        self.bulk("feature", self.a)
        self.a.refresh_from_db(); self.b.refresh_from_db()
        self.assertEqual((self.a.is_active, self.a.is_featured, self.b.is_active), (True, True, False))

    def test_bulk_delete_keeps_reviewed_products(self):
        Review.objects.create(product=self.b, name="Test", rating=5, title="t", body="b")
        r = self.bulk("delete", self.a, self.b)
        self.assertEqual(list(Product.objects.values_list("name", flat=True)), ["Beta"])
        self.assertEqual(Review.objects.count(), 1)
        self.assertRedirects(r, "/dashboard/products/", fetch_redirect_response=False)

    def test_columns_counts_filters_and_sorting(self):
        v = Product.objects.create(name="Gamma", sku="G1", category=self.category, regular_price=1,
                                   product_type=Product.ProductType.VARIABLE)
        ProductVariation.objects.create(product=v, sku="G1-A", regular_price=900, stock_quantity=1)
        ProductVariation.objects.create(product=v, sku="G1-B", regular_price=1500, stock_quantity=0)
        page = self.client.get(reverse("dashboard:product_list"))
        self.assertContains(page, "£900 – £1,500")
        self.assertContains(page, "Drafts <span>(1)</span>", html=False)
        self.assertContains(page, '<mark class="instock">In stock</mark>', html=False)
        names = lambda r: [p.name for p in r.context["products"]]  # noqa: E731
        self.assertEqual(names(self.client.get(reverse("dashboard:product_list") + "?sort=-sku")), ["Gamma", "Beta", "Alpha"])
        self.assertEqual(names(self.client.get(reverse("dashboard:product_list") + "?brand=H+Diamond")), ["Beta"])
        self.assertTrue({"Alpha", "Beta"} <= set(names(self.client.get(reverse("dashboard:product_list") + "?stock=outofstock"))))
        Product.objects.filter(pk=self.a.pk).update(made_to_order=True)
        self.assertEqual(names(self.client.get(reverse("dashboard:product_list") + "?stock=backorder")), ["Alpha"])


class PhotoTests(Base):
    def test_variation_primary_swap_and_order(self):
        p = Product.objects.create(name="Var", sku="V1", category=self.category, regular_price=1,
                                   product_type=Product.ProductType.VARIABLE)
        v = ProductVariation.objects.create(product=p, sku="V1-A", regular_price=500, image=jpg("main.jpg"))
        g1 = VariationImage.objects.create(variation=v, image=jpg("g1.jpg"), sort_order=1)
        g2 = VariationImage.objects.create(variation=v, image=jpg("g2.jpg"), sort_order=2)
        from apps.dashboard.views import arrange_variation_galleries
        arrange_variation_galleries(p, {f"vimg_sort_{g1.pk}": "20", f"vimg_sort_{g2.pk}": "10",
                                        f"vimg_primary_{v.pk}": str(g2.pk)})
        v.refresh_from_db(); g1.refresh_from_db(); g2.refresh_from_db()
        self.assertIn("g2", v.image.name)          # chosen photo is now the primary image
        self.assertIn("main", g2.image.name)       # the old primary moved into the gallery: no file lost
        self.assertEqual((g2.sort_order, g1.sort_order), (10, 20))

    def test_replacing_a_gallery_photo_removes_the_old_file(self):
        p = Product.objects.create(name="Band", sku="BAND", category=self.category, regular_price=300)
        photo = ProductImage.objects.create(product=p, image=jpg("old.jpg"))
        old_path = os.path.join(settings.MEDIA_ROOT, photo.image.name)
        data = dict(FORMSETS, name="Band", sku="BAND", category=self.category.pk, product_type="simple",
                    regular_price="300", metal_type="18k_gold", stock_quantity="0", is_active="on",
                    **{"images-TOTAL_FORMS": "1", "images-INITIAL_FORMS": "1", "images-0-id": photo.pk,
                       "images-0-sort_order": "0", "images-0-image": jpg("new.jpg")})
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("dashboard:product_edit", args=[p.pk]), data)
        photo.refresh_from_db()
        self.assertIn("new", photo.image.name)
        self.assertFalse(os.path.exists(old_path))


class ListBottomBarAndCardButtonTests(Base):
    def test_bottom_bulk_actions_bar_works(self):
        p = Product.objects.create(name="Delta", sku="D1", category=self.category, regular_price=100)
        self.client.post(reverse("dashboard:product_bulk"), {"action": "", "action2": "draft", "ids": [p.pk]})
        p.refresh_from_db()
        self.assertFalse(p.is_active)

    def test_homepage_card_button_is_the_last_item_of_the_card(self):
        from apps.website.models import HomeProductCard
        p = Product.objects.create(name="Echo", sku="E1", category=self.category, regular_price=100, made_to_order=True)
        HomeProductCard.objects.create(section="favourites", product=p, sort_order=0)
        self.client.logout()
        html = self.client.get("/").content.decode()
        card = html[html.index('data-href="%s"' % p.get_absolute_url()):]
        card = card[:card.index('class="card-action"') + 400]
        self.assertLess(card.index('class="text"'), card.index('class="card-action"'))  # after name and price
        self.assertIn("Quick add", card)


def make_variable_product(test):
    """Product "Var" with three colour variations (shared by the deletion and many-variations tests)."""
    test.product = Product.objects.create(name="Var", sku="VD1", category=test.category, regular_price=1,
                                          product_type=Product.ProductType.VARIABLE)
    golds = list(test.colour.values.all()[:3])
    test.product.variation_values.add(*golds)
    test.product.variation_attributes.add(test.colour)
    for i, g in enumerate(golds):
        v = ProductVariation.objects.create(product=test.product, sku=f"VD1-{i}", regular_price=500 + i, sort_order=i)
        v.attribute_values.add(g)
    test.golds = golds


class VariationDeletingTests(Base):
    def setUp(self):
        super().setUp()
        make_variable_product(self)

    def post(self, delete=(), ticked=None, **extra):
        rows = list(self.product.variations.order_by("sort_order"))
        data = dict(FORMSETS, name="Var", sku="VD1", category=self.category.pk, product_type="variable",
                    price_prefix="from", metal_type="18k_gold", stock_quantity="0", is_active="on",
                    variation_values=[g.pk for g in (ticked or self.golds)], variation_attr=[self.colour.pk],
                    **{"variations-TOTAL_FORMS": str(len(rows)), "variations-INITIAL_FORMS": str(len(rows))})
        for i, v in enumerate(rows):
            data.update({f"variations-{i}-id": v.pk, f"variations-{i}-attr_{self.colour.pk}": v.attribute_values.get().pk,
                         f"variations-{i}-sku": v.sku, f"variations-{i}-regular_price": str(v.regular_price),
                         f"variations-{i}-stock_quantity": "0", f"variations-{i}-availability": v.availability,
                         f"variations-{i}-is_active": "on", f"variations-{i}-sort_order": str(i)})
            if i in delete:
                data[f"variations-{i}-DELETE"] = "on"
        data.update(extra)
        return self.client.post(reverse("dashboard:product_edit", args=[self.product.pk]), data, follow=True)

    def test_remove_deletes_the_variation_and_says_so(self):
        r = self.post(delete=[1], save_continue="1")
        self.assertEqual(self.product.variations.count(), 2)
        self.assertContains(r, "1 variation(s) deleted.")

    def test_delete_all(self):
        self.post(delete=[0, 1, 2], save_continue="1")
        self.assertEqual(self.product.variations.count(), 0)

    def test_a_missing_photo_file_does_not_stop_saving(self):
        v = self.product.variations.first()
        VariationImage.objects.create(variation=v, image="products/variations/gallery/gone-from-disk.jpg")
        ProductVariation.objects.filter(pk=v.pk).update(image="products/variations/gone-too.jpg")
        r = self.post(delete=[2], save_continue="1")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.product.variations.count(), 2)

    def test_unticking_a_value_still_in_use_is_explained(self):
        r = self.post(ticked=self.golds[:2], save_continue="1")
        self.assertContains(r, "stayed ticked because variations still use it")
        self.assertIn(self.golds[2], self.product.variation_values.all())


class ManyVariationsTests(Base):
    """A product with many variations sends well over Django's default 1,000 form fields on every save."""

    def setUp(self):
        super().setUp()
        make_variable_product(self)

    def test_saving_a_product_with_80_variations_works(self):
        sizes = list(self.size.values.all())
        golds = list(self.colour.values.all())
        self.product.variation_attributes.add(self.size)
        self.product.variation_values.add(*sizes)
        n = 0
        for g in golds:
            for s in sizes:
                if n >= 80:
                    break
                if ProductVariation.objects.filter(product=self.product, attribute_values=g).filter(attribute_values=s).exists():
                    continue
                v = ProductVariation.objects.create(product=self.product, sku=f"MANY-{n}", regular_price=500, sort_order=10 + n)
                v.attribute_values.add(g, s)
                n += 1
        self.product.variations.filter(sku__startswith="VD1-").delete()
        rows = list(self.product.variations.order_by("sort_order"))
        data = dict(FORMSETS, name="Var", sku="VD1", category=self.category.pk, product_type="variable",
                    price_prefix="from", metal_type="18k_gold", stock_quantity="0", is_active="on", save_continue="1",
                    variation_values=[v.pk for v in golds + sizes], variation_attr=[self.colour.pk, self.size.pk],
                    **{"variations-TOTAL_FORMS": str(len(rows)), "variations-INITIAL_FORMS": str(len(rows))})
        for i, v in enumerate(rows):
            vals = {a.attribute_id: a.pk for a in v.attribute_values.all()}
            data.update({f"variations-{i}-id": v.pk, f"variations-{i}-attr_{self.colour.pk}": vals[self.colour.pk],
                         f"variations-{i}-attr_{self.size.pk}": vals[self.size.pk], f"variations-{i}-sku": v.sku,
                         f"variations-{i}-regular_price": "500", f"variations-{i}-stock_quantity": "0",
                         f"variations-{i}-availability": v.availability, f"variations-{i}-is_active": "on",
                         f"variations-{i}-sort_order": str(i), f"variations-{i}-name": "", f"variations-{i}-description": "",
                         f"variations-{i}-weight": "", f"variations-{i}-dimensions": "", f"variations-{i}-sale_price": "",
                         f"variations-{i}-sale_start": "", f"variations-{i}-sale_end": ""})
        data["variations-0-DELETE"] = "on"
        self.assertGreater(sum(len(v) if isinstance(v, list) else 1 for v in data.values()), 1000)
        r = self.client.post(reverse("dashboard:product_edit", args=[self.product.pk]), data, follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.product.variations.count(), len(rows) - 1)
