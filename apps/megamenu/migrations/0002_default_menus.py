"""Data only, once: the starting mega menus of an existing website (see default_menus.py). Adds the missing header
links, categories and attribute values; no product, order, customer or picture is changed. A brand-new, empty
database is filled by `setup_site` instead."""
from django.db import migrations


def forwards(apps, schema_editor):
    from apps.megamenu.default_menus import load_default_menus

    if apps.get_model("website", "NavLink").objects.filter(location="header").exists():
        load_default_menus(apps.get_model)


class Migration(migrations.Migration):
    dependencies = [("megamenu", "0001_initial"), ("products", "0013_add_missing_variation_attributes"),
                    ("website", "0008_product_page_settings")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
