"""The public mega menu, its links and collection pages, and the shop filters behind them."""
import importlib
from io import StringIO

from django.apps import apps as real_apps
from django.contrib.staticfiles import finders
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.megamenu.default_menus import NAVIGATION, load_default_menus
from apps.megamenu.links import is_safe_url
from apps.megamenu.models import MegaMenu, MegaMenuColumn, MegaMenuItem
from apps.products.models import Attribute, AttributeValue, Category, Product
from apps.website.models import NavLink


class WithMenus(TestCase):
    @classmethod
    def setUpTestData(cls):
        # The header of the live website before this version, plus one link the owner added
        for i, (label, url) in enumerate([("Home", "/"), ("Engagement Rings", "/shop/category/engagement-rings/"),
                                          ("Workshop", "/#workshop"), ("My own link", "/faqs/")]):
            NavLink.objects.create(location="header", label=label, url=url, sort_order=i)
        cls.rings = Category.objects.create(name="Engagement Rings", description="Kept text")
        load_default_menus(real_apps.get_model)

    def product(self, name, category="engagement-rings", ticks=(), **kwargs):
        kwargs.setdefault("sku", name.upper().replace(" ", "-")[:50])
        p = Product.objects.create(name=name, category=Category.objects.get(slug=category), regular_price=100, **kwargs)
        for attribute, value in ticks:
            p.variation_values.add(AttributeValue.objects.get(attribute__slug=attribute, value=value))
        return p

    def found(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, url)
        return {p.name for p in response.context["products"]}

    def item(self, menu, title, heading=None):
        items = MegaMenuItem.objects.filter(column__menu__name=menu, title=title)
        return (items.filter(column__heading=heading) if heading else items).get()


class DefaultMenuTests(WithMenus):
    def test_the_eight_header_links_in_order_and_own_links_kept(self):
        labels = list(NavLink.objects.filter(location="header").values_list("label", flat=True))
        self.assertEqual(labels, [n[0] for n in NAVIGATION] + ["My own link"])
        self.assertEqual(NavLink.objects.count(), 9)

    def test_existing_category_is_reused_and_loading_twice_changes_nothing(self):
        self.assertEqual(Category.objects.get(slug="engagement-rings").description, "Kept text")
        before = (MegaMenuItem.objects.count(), Category.objects.count(), AttributeValue.objects.count())
        self.assertEqual(load_default_menus(real_apps.get_model), 0)
        self.assertEqual(before, (MegaMenuItem.objects.count(), Category.objects.count(), AttributeValue.objects.count()))
        self.assertFalse(Product.objects.exists())

    def test_requested_columns(self):
        expected = {
            "Wedding Rings": [("Womens", 7), ("Mens", 3), ("Ready to ship", 1)],
            "Engagement Rings": [("Create your own", 5), ("By shape", 10), ("By style", 5), ("Diamonds", 2), ("", 0)],
            "Jewellery": [("Earrings", 5), ("Pendants", 4)],
            "Diamonds": [("Earth-mined diamonds", 10), ("Lab-grown diamonds", 10), ("Diamond colour", 11),
                         ("Start with a diamond", 3), ("Discover", 4)],
            "Gemstones": [("Search by gemstone", 10), ("Search by shape", 10), ("Search by colour", 9),
                          ("Start with a gemstone", 3), ("Discover", 4)]}
        self.assertEqual({m.name: [(c.heading, c.items.count()) for c in m.columns.all()] for m in MegaMenu.objects.all()},
                         expected)

    def test_every_item_opens_a_page_and_every_picture_exists(self):
        for item in MegaMenuItem.objects.select_related(*MegaMenuItem.RELATED):
            item.full_clean()
            self.assertEqual(self.client.get(item.url).status_code, 200, item.url)
            if item.library_image:
                self.assertTrue(finders.find(item.library_image), item.library_image)
        for column in MegaMenuColumn.objects.all():
            column.full_clean()
            if column.button_url:
                self.assertEqual(self.client.get(column.button_url).status_code, 200)

    def test_picture_columns_have_different_pictures(self):
        for column in MegaMenuColumn.objects.filter(kind="images"):
            names = list(column.items.values_list("library_image", flat=True))
            self.assertEqual(len(names), len(set(names)), column.heading)

    def test_migration_leaves_an_empty_database_alone(self):
        MegaMenu.objects.all().delete()
        NavLink.objects.all().delete()
        importlib.import_module("apps.megamenu.migrations.0002_default_menus").forwards(real_apps, None)
        self.assertFalse(MegaMenu.objects.exists())


class HeaderTests(WithMenus):
    def menu(self):
        return self.client.get("/faqs/").content.decode().split('id="siteMenu"')[1].split("</header>")[0]

    def test_shown_hidden_and_escaped(self):
        html = self.menu()
        self.assertEqual(html.count('class="mega"'), 5)
        self.assertIn("Crafted for your", html)
        round_ring = self.item("Engagement Rings", "Round")
        self.assertIn(f'href="{round_ring.url}"', html)
        MegaMenuItem.objects.filter(pk=round_ring.pk).update(is_active=False)
        MegaMenuColumn.objects.filter(heading="By style").update(is_active=False)
        MegaMenu.objects.filter(name="Jewellery").update(is_active=False)
        MegaMenuItem.objects.filter(title="Peridot").update(title="<script>x</script>")
        html = self.menu()
        self.assertNotIn(f'href="{round_ring.url}"', html)
        self.assertNotIn("By style", html)
        self.assertNotIn("All earrings", html)
        self.assertIn(">JEWELLERY</a></li>", html)
        self.assertNotIn("<script>x", html)

    def test_unsafe_address_is_refused_and_never_shown(self):
        for bad in ["javascript:alert(1)", "//evil.test/", "data:text/html,x", " /x", "/\\evil.test", "java\nscript:x", ""]:
            self.assertFalse(is_safe_url(bad), bad)
        for good in ["/shop/", "/#workshop", "https://example.com/a", "mailto:a@b.c", "tel:+44"]:
            self.assertTrue(is_safe_url(good), good)
        item = self.item("Diamonds", "Bespoke design")
        item.custom_url = "javascript:alert(1)"
        with self.assertRaises(ValidationError):
            item.full_clean()
        item.save()
        self.assertNotIn("javascript:", self.menu())

    def test_menu_costs_three_queries(self):
        with CaptureQueriesContext(connection, ) as queries:
            self.client.get("/faqs/")
        self.assertEqual(len([q for q in queries if '"megamenu_' in q["sql"]]), 3)


class FilterTests(WithMenus):
    def test_emerald_shape_and_emerald_gemstone_are_separate(self):
        self.product("Cut one", "gemstones", [("diamond-shape", "Emerald")])
        self.product("Stone one", "gemstones", [("gemstone", "Emerald")])
        self.product("Emerald cut sapphire", "gemstones", material="Sapphire")
        self.assertEqual(self.found(self.item("Gemstones", "Emerald", "Search by shape").url), {"Cut one"})
        self.assertEqual(self.found(self.item("Gemstones", "Emerald", "Search by gemstone").url), {"Stone one"})
        self.assertEqual(self.found(self.item("Gemstones", "Sapphire").url), {"Emerald cut sapphire"})

    def test_diamond_type_and_shape_together(self):
        self.product("A", "diamonds", [("diamond-shape", "Round"), ("diamond-type", "Lab-grown")])
        self.product("B", "diamonds", [("diamond-shape", "Round"), ("diamond-type", "Natural")])
        self.product("C", "diamonds", [("diamond-shape", "Oval"), ("diamond-type", "Lab-grown")])
        self.product("D", "diamonds", [("diamond-shape", "Round")], material="Lab-grown diamond")
        self.product("Hidden", "diamonds", [("diamond-shape", "Round"), ("diamond-type", "Natural")], is_active=False)
        self.assertEqual(self.found(self.item("Diamonds", "Round", "Lab-grown diamonds").url), {"A", "D"})
        self.assertEqual(self.found(self.item("Diamonds", "Round", "Earth-mined diamonds").url), {"B"})
        self.assertEqual(self.found("/shop/category/diamonds/?diamond=lab-grown"), {"A", "C", "D"})
        self.assertEqual(self.found("/shop/?diamond=not-a-type"), set())

    def test_untagged_products_match_by_name_until_ticked(self):
        self.product("Mia Hidden Halo ring")
        self.product("Eva Halo ring")
        plain = self.product("Zoe Solitaire ring")
        self.assertEqual(self.found(self.item("Engagement Rings", "Halo").url), {"Eva Halo ring"})
        self.assertEqual(self.found(self.item("Engagement Rings", "Hidden Halo").url), {"Mia Hidden Halo ring"})
        plain.variation_values.add(AttributeValue.objects.get(attribute__slug="setting-style", value="Trilogy"))
        self.assertEqual(self.found(self.item("Engagement Rings", "Solitaire").url), set())
        self.assertEqual(self.found(self.item("Engagement Rings", "Trilogy").url), {"Zoe Solitaire ring"})

    def test_colours_and_labels(self):
        self.product("Red stone", "gemstones", [("stone-colour", "Red")], stock_quantity=2, is_best_seller=True)
        self.product("White stone", "diamonds", [("stone-colour", "White")], made_to_order=True)
        self.product("Pink diamond", "diamonds", [("stone-colour", "Pink")])
        self.product("Ruby pendant", "pendants")
        self.product("Diamond pendant", "pendants")
        self.assertEqual(self.found(self.item("Gemstones", "Red").url), {"Red stone"})
        self.assertEqual(self.found(self.item("Gemstones", "Best sellers").url), {"Red stone"})
        self.assertEqual(self.found(self.item("Gemstones", "Ready to ship").url), {"Red stone"})
        self.assertEqual(self.found(self.item("Diamonds", "Ready to ship").url), set())
        self.assertEqual(self.found(self.item("Engagement Rings", "Start with a coloured diamond").url), {"Pink diamond"})
        self.assertEqual(self.found(self.item("Jewellery", "Gemstone").url), {"Ruby pendant"})

    def test_variation_values_count(self):
        p = self.product("Variable", product_type="variable")
        v = p.variations.create(sku="V1", regular_price=10)
        v.attribute_values.add(AttributeValue.objects.get(attribute__slug="gemstone", value="Ruby"))
        self.assertEqual(self.found("/shop/?stone=ruby"), {"Variable"})
        p.variations.update(is_active=False)
        self.assertEqual(self.found("/shop/?stone=ruby"), set())

    def test_subcategory_products_are_in_the_parent_category(self):
        self.product("Band", "mens-plain-wedding-rings")
        self.assertEqual(self.found("/shop/category/wedding-rings/"), {"Band"})
        self.assertEqual(self.found(self.item("Wedding Rings", "Men's Plain Wedding Rings").url), {"Band"})

    def test_renamed_attribute_slug_still_works(self):
        Attribute.objects.filter(slug="gemstone").update(slug="my-stones")
        self.product("Ring", ticks=[("my-stones", "Ruby")])
        self.assertEqual(self.found("/shop/?stone=ruby"), {"Ring"})


class CollectionPageTests(WithMenus):
    def test_title_breadcrumb_seo_and_removable_filters(self):
        item = self.item("Diamonds", "Round", "Lab-grown diamonds")
        MegaMenuItem.objects.filter(pk=item.pk).update(description="Our round ones")
        response = self.client.get(item.url)
        self.assertContains(response, "<h1>Round lab-grown diamonds</h1>", html=True)
        self.assertContains(response, "<title>Round lab-grown diamonds |")
        self.assertContains(response, '<meta name="description" content="Our round ones">', html=True)
        self.assertContains(response, f'<link rel="canonical" href="http://testserver{item.url}">', html=True)
        self.assertContains(response, 'href="/shop/category/diamonds/">Diamonds</a>')
        self.assertContains(response, 'aria-current="page"')
        self.assertContains(response, "Nothing to show here online yet")
        links = {f["name"]: f["remove_url"] for f in response.context["active_filters"]}
        self.assertEqual(links, {"Round": "/shop/category/diamonds/?diamond=lab-grown",
                                 "Lab-grown": "/shop/category/diamonds/?shape=round"})
        for url in links.values():
            self.assertEqual(self.client.get(url).status_code, 200)
        self.assertContains(response, 'name="shape" value="round" checked')

    def test_pagination_and_extra_filters_stay(self):
        for i in range(13):
            self.product(f"Solitaire {i}")
        url = self.item("Engagement Rings", "Solitaire").url
        self.assertEqual(len(self.found(url)), 12)
        self.assertEqual(len(self.found(url + "?page=2")), 1)
        self.assertEqual(self.found(url + "?q=Solitaire+7"), {"Solitaire 7"})

    def test_hidden_unknown_and_plain_category_items(self):
        item = self.item("Engagement Rings", "Oval")
        MegaMenuItem.objects.filter(pk=item.pk).update(is_active=False)
        self.assertRedirects(self.client.get(item.url), "/shop/category/engagement-rings/?shape=oval")
        self.assertEqual(self.client.get("/collection/nothing/").status_code, 404)
        plain = self.item("Jewellery", "All earrings")
        self.assertRedirects(self.client.get(reverse("megamenu:collection", args=[plain.slug])), "/shop/category/earrings/")
        Category.objects.filter(slug="engagement-rings").update(is_active=False)
        self.assertEqual(self.client.get(self.item("Engagement Rings", "Round").url).status_code, 404)

    def test_deleted_category_does_not_break_the_menu(self):
        Category.objects.filter(slug="pendants").delete()
        self.assertEqual(self.client.get("/faqs/").status_code, 200)
        self.assertEqual(self.client.get(self.item("Jewellery", "Gemstone").url).status_code, 200)

    def test_bespoke_link_fills_in_the_interest(self):
        self.assertContains(self.client.get(self.item("Diamonds", "Bespoke design").url), 'value="Bespoke design"')


class ReleaseTests(TestCase):
    def test_only_production_builds_touch_the_database(self):
        import os
        from unittest.mock import patch
        for env, text in [("preview", "left alone"), ("", "left alone"), ("production", "up to date")]:
            out = StringIO()
            with patch.dict(os.environ, {"VERCEL_ENV": env}):
                call_command("vercel_release", stdout=out)
            self.assertIn(text, out.getvalue())
