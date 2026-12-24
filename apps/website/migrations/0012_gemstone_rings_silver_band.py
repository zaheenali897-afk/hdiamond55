"""Data only: the owner's silver ring picture goes on the homepage card "Gemstone rings", in place of the picture that
0010 put there. A picture chosen in the dashboard since then is never replaced; the old file stays in storage."""
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.db import migrations

OLD, NEW = "gemstone-ring-emerald", "engraving2-BplX90Jx.jpg"


def forwards(apps, schema_editor):
    path = Path(settings.BASE_DIR) / "static" / "images" / NEW
    for card in apps.get_model("website", "ContentCard").objects.filter(
            section="promo", title__iexact="Gemstone rings", image__contains=OLD):
        with path.open("rb") as fh:
            card.image.save(NEW, File(fh), save=False)
        card.image_file = NEW
        card.save(update_fields=["image", "image_file"])


class Migration(migrations.Migration):
    dependencies = [("website", "0011_benefit_icons")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
