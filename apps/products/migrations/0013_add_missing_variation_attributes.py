"""Data only: add the "Metal Colour" and "Ring Size" attributes if they are missing (see variation_attributes.py).
Nothing is changed or deleted; running it on a site that already has them does nothing."""
from django.db import migrations


def forwards(apps, schema_editor):
    from apps.products.variation_attributes import ensure_variation_attributes

    ensure_variation_attributes(apps.get_model("products", "Attribute"), apps.get_model("products", "AttributeValue"),
                                apps.get_model("products", "MetalColour"), apps.get_model("products", "RingSize"))


class Migration(migrations.Migration):
    dependencies = [("products", "0012_copy_diamond_shapes_to_attribute")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
