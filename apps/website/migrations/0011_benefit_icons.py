"""The benefits strip under the hero gets the eight benefits and line icons of the original website. Only cards that
still have their first title and icon change; anything edited in the dashboard stays as it is."""
from django.db import migrations, models

# (title, icon) now -> (title, icon) of the original website, in its order
CARDS = [
    ("30 Day Returns", "fa-solid fa-arrow-rotate-left", "30 Day Returns", "line-return"),
    ("Certified Diamonds", "fa-solid fa-shield-halved", "GIA & IGI Certified", "line-shield"),
    ("Ethically Guided", "fa-regular fa-heart", "UK Hallmarked", "line-medal"),
    ("Free UK Delivery", "fa-solid fa-truck-fast", "Free UK Delivery", "line-truck"),
    ("Lifetime Aftercare", "fa-solid fa-award", "Lifetime Aftercare", "line-heart"),
    ("Complimentary Resize", "fa-solid fa-circle-minus", "Complimentary Resize", "line-resize"),
    ("Gift Presentation", "fa-solid fa-gift", "Gift Presentation", "line-gift"),
    ("Hatton Garden Makers", "fa-regular fa-gem", "Hatton Garden Makers", "line-diamond"),
]


def forwards(apps, schema_editor):
    cards = apps.get_model("website", "ContentCard").objects.filter(section="features")
    untouched = set(cards.values_list("title", "icon")) == {(title, icon) for title, icon, _, _ in CARDS}
    for position, (old_title, old_icon, title, icon) in enumerate(CARDS):
        changes = {"title": title, "icon": icon}
        if untouched:  # own cards or titles: keep the order chosen in the dashboard
            changes["sort_order"] = position
        cards.filter(title=old_title, icon=old_icon).update(**changes)


class Migration(migrations.Migration):
    dependencies = [("website", "0010_gemstone_rings_picture")]
    operations = [
        migrations.AlterField(
            model_name="contentcard", name="icon",
            field=models.CharField(
                blank=True, max_length=60,
                help_text="Feature strip: line-return, line-shield, line-medal, line-truck, line-heart, line-resize, "
                          "line-gift or line-diamond. A Font Awesome class also works, e.g. fa-solid fa-truck-fast."),
        ),
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
