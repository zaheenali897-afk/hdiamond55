"""Copies the “Diamond shapes” list into the Diamond Shape attribute and ticks each product's shape as one of its
attribute values. Additive only: nothing is deleted or changed in the old list or the products' shape field."""
from django.db import migrations


def forwards(apps, schema_editor):
    from apps.products.shapes import sync_diamond_shapes
    sync_diamond_shapes(apps.get_model("products", "Attribute"), apps.get_model("products", "AttributeValue"),
                        apps.get_model("products", "DiamondShape"), apps.get_model("products", "Product"), align_order=True)


class Migration(migrations.Migration):
    dependencies = [("products", "0011_attribute_is_diamond_shape")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
