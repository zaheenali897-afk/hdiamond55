"""Data only: 0002 added a second “Asscher” diamond shape (without a picture) on websites where the existing one was
spelled “Assher”. The two become one: the original keeps its picture, position and address (?shape=asscher) and gets
the correct spelling; every menu item, product and variation that used the second one now uses the original.
Nothing happens on a website without that pair."""
from django.db import migrations


def forwards(apps, schema_editor):
    AttributeValue = apps.get_model("products", "AttributeValue")
    Product, Variation = apps.get_model("products", "Product"), apps.get_model("products", "ProductVariation")
    Item = apps.get_model("megamenu", "MegaMenuItem")
    shapes = AttributeValue.objects.filter(attribute__is_diamond_shape=True)
    for original in shapes.filter(value__iexact="Assher"):
        second = shapes.filter(attribute_id=original.attribute_id, value__iexact="Asscher").first()
        if second is None or second.image:  # no pair, or one that somebody has worked on since: leave it
            continue
        Item.objects.filter(shape=second).update(shape=original)
        for product in Product.objects.filter(variation_values=second):
            product.variation_values.add(original)
        for variation in Variation.objects.filter(attribute_values=second):
            variation.attribute_values.add(original)
        second.delete()
        original.value = "Asscher"
        original.save(update_fields=["value"])


class Migration(migrations.Migration):
    dependencies = [("megamenu", "0002_default_menus"), ("products", "0013_add_missing_variation_attributes")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
