"""Diamond shapes managed as an attribute: the "Diamond Shape" attribute (marked "Use as Diamond shapes") drives
the homepage shape strip, the shop's shape filter and the product pages; the old list is copied into it."""
from django.urls import reverse

from apps.products.models import Attribute, AttributeValue, DiamondShape, Product, ProductVariation
from apps.products.shapes import shape_values, sync_diamond_shapes

from .test_woocommerce_upgrade import Base


def sync():
    return sync_diamond_shapes(Attribute, AttributeValue, DiamondShape, Product)


class DiamondShapeAttributeTests(Base):
    def setUp(self):
        super().setUp()
        self.shape_attr = Attribute.objects.get(is_diamond_shape=True)
        self.pear = self.shape_attr.values.get(value="Pear")
        self.oval = self.shape_attr.values.get(value="Oval")

    def test_setup_copied_every_shape_in_its_order(self):
        self.assertEqual([v.value for v in shape_values()],
                         list(DiamondShape.objects.filter(is_active=True).order_by("sort_order", "pk")
                              .values_list("name", flat=True)))
        before = AttributeValue.objects.count()
        sync()  # running it again never duplicates anything
        self.assertEqual(AttributeValue.objects.count(), before)

    def test_old_product_shape_becomes_an_attribute_value(self):
        p = Product.objects.create(name="Old", sku="OLD", category=self.category, regular_price=100,
                                   diamond_shape=DiamondShape.objects.get(name="Pear"))
        sync()
        self.assertIn(self.pear, p.variation_values.all())
        self.assertEqual(p.diamond_shape.name, "Pear")  # the old field is left as it was

    def test_homepage_strip_follows_the_attribute(self):
        self.pear.value = "Pear cut"
        self.pear.save()
        self.oval.is_active = False
        self.oval.save()
        html = self.client.get("/").content.decode()
        self.assertIn("PEAR CUT", html)
        self.assertNotIn("<p>OVAL</p>", html)
        self.assertIn("/shop/?shape=pear", html)

    def test_shop_filter_uses_simple_products_value_and_variations(self):
        simple = Product.objects.create(name="Simple pear", sku="S1", category=self.category, regular_price=100)
        simple.variation_values.add(self.pear)
        variable = Product.objects.create(name="Variable", sku="V1", category=self.category, regular_price=1,
                                          product_type=Product.ProductType.VARIABLE)
        v = ProductVariation.objects.create(product=variable, sku="V1-P", regular_price=900, stock_quantity=1)
        v.attribute_values.add(self.pear)
        other = Product.objects.create(name="Oval only", sku="O1", category=self.category, regular_price=100)
        other.variation_values.add(self.oval)
        names = {p.name for p in self.client.get(reverse("products:shop") + "?shape=pear").context["products"]}
        self.assertEqual(names, {"Simple pear", "Variable"})

    def test_product_page_shows_the_shape_picture_not_a_text_row(self):
        p = Product.objects.create(name="Simple pear", sku="S1", category=self.category, regular_price=100)
        p.variation_values.add(self.pear)
        page = self.client.get(p.get_absolute_url())
        self.assertContains(page, "View with Diamond Shape : <b>Pear</b>", html=False)
        self.assertNotContains(page, "<dt>Diamond Shape</dt>", html=False)

    def test_dashboard_menu_opens_the_shape_attribute_and_the_flag_is_editable(self):
        r = self.client.get(reverse("dashboard:diamond_shapes"))
        self.assertRedirects(r, reverse("dashboard:attribute_edit", args=[self.shape_attr.pk]))
        page = self.client.get(reverse("dashboard:attribute_edit", args=[self.shape_attr.pk]))
        self.assertContains(page, 'name="is_diamond_shape"')

    def test_saving_a_product_keeps_its_old_shape_field(self):
        p = Product.objects.create(name="Old", sku="OLD", category=self.category, regular_price=100,
                                   diamond_shape=DiamondShape.objects.get(name="Pear"))
        from .test_woocommerce_upgrade import FORMSETS
        self.client.post(reverse("dashboard:product_edit", args=[p.pk]), dict(
            FORMSETS, name="Old", sku="OLD", category=self.category.pk, product_type="simple", regular_price="100",
            metal_type="18k_gold", stock_quantity="0", is_active="on", save_continue="1"))
        p.refresh_from_db()
        self.assertEqual(p.diamond_shape.name, "Pear")


class ColourPhotosNoticeTests(Base):
    def test_editor_lists_colours_without_their_own_photos(self):
        from apps.products.models import MetalColour, ProductImage
        from .test_woocommerce_upgrade import jpg
        p = Product.objects.create(name="Ring", sku="R1", category=self.category, regular_price=100)
        yellow, rose = MetalColour.objects.get(name="18K Yellow Gold"), MetalColour.objects.get(name="18K Rose Gold")
        p.metal_colours.add(yellow, rose)
        ProductImage.objects.create(product=p, image=jpg("y.jpg"))
        page = self.client.get(reverse("dashboard:product_edit", args=[p.pk]))
        self.assertContains(page, "No photos of: <b>18K Yellow Gold, 18K Rose Gold</b>", html=False)
        ProductImage.objects.create(product=p, metal_colour=rose, image=jpg("r.jpg"))
        page = self.client.get(reverse("dashboard:product_edit", args=[p.pk]))
        self.assertContains(page, "No photos of: <b>18K Yellow Gold</b>", html=False)
