"""Data only: the homepage card "Gemstone rings" shows a ring with gemstones again (the emerald ring of 0010) in place of
the plain silver band of 0012. A picture chosen in the dashboard since then is never replaced; the old file stays."""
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
    dependencies = [("website", "0013_homepage_editor")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
