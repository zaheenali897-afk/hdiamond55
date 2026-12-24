"""Homepage review: hero heading and the picture of the "Gemstone rings" card."""
import importlib

from django.apps import apps
from django.test import TestCase

from apps.products.tests.helpers import MediaTestMixin
from apps.website.models import ContentCard, HomePage

change_picture = importlib.import_module("apps.website.migrations.0010_gemstone_rings_picture").forwards


class HomepageReviewTests(MediaTestMixin, TestCase):
    def test_a_small_word_joins_the_second_line(self):
        for first, second, lines in (("Engagement Rings in", "Hatton Garden", ("Engagement Rings", "in Hatton Garden")),
                                     ("Rings made in London", "", ("Rings made in London", "")),
                                     ("Fine rings", "London", ("Fine rings", "London")), ("In", "London", ("In", "London"))):
            self.assertEqual(HomePage(hero_heading=first, hero_heading_italic=second).hero_lines, lines)
        page = self.client.get("/")
        self.assertContains(page, "<h1>Engagement Rings</h1>")
        self.assertContains(page, "<h2>in Hatton Garden</h2>")

    def test_only_the_original_picture_is_replaced(self):
        old = ContentCard.objects.create(section="promo", title="Gemstone rings", image="cards/engraving2-BplX90Jx_a1.jpg")
        own = ContentCard.objects.create(section="promo", title="Gemstone rings", image="cards/my-sapphire.jpg")
        change_picture(apps, None)
        old.refresh_from_db()
        own.refresh_from_db()
        self.assertIn("gemstone-ring-emerald", old.image.name)
        self.assertEqual(own.image.name, "cards/my-sapphire.jpg")
