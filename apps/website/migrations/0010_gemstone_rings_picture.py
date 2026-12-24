"""Data only: the homepage card "Gemstone rings" showed the plain wedding band of the original HTML. It gets a ring with
emeralds (cropped from the website's own section3-BH-GDSTR.jpg). A picture chosen in the dashboard is never replaced,
and the old file stays in storage."""
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.db import migrations

OLD, NEW = "engraving2-BplX90Jx", "gemstone-ring-emerald.jpg"


def forwards(apps, schema_editor):
    path = Path(settings.BASE_DIR) / "static" / "images" / NEW
    for card in apps.get_model("website", "ContentCard").objects.filter(
            section="promo", title__iexact="Gemstone rings", image__contains=OLD):
        with path.open("rb") as fh:
            card.image.save(NEW, File(fh), save=False)
        card.image_file = NEW
        card.save(update_fields=["image", "image_file"])


class Migration(migrations.Migration):
    dependencies = [("website", "0009_product_sections")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
