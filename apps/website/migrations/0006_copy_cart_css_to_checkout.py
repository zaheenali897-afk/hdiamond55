"""Before this version one CSS entry ("Bag & checkout") styled both pages. Now they are separate.
So that nothing on the live site changes, any existing bag CSS is COPIED to the new checkout entry.
Nothing is deleted or overwritten (if a checkout entry already exists it is left alone)."""
from django.db import migrations


def copy_cart_css(apps, schema_editor):
    CustomStyle = apps.get_model("website", "CustomStyle")
    cart = CustomStyle.objects.filter(scope="cart", page__isnull=True).first()
    if cart and not CustomStyle.objects.filter(scope="checkout", page__isnull=True).exists():
        CustomStyle.objects.create(scope="checkout", css=cart.css, draft_css=cart.draft_css, is_active=cart.is_active,
                                   published_at=cart.published_at, updated_by_id=cart.updated_by_id)


class Migration(migrations.Migration):
    dependencies = [("website", "0005_checkout_wishlist_scopes_login_register_texts")]
    operations = [migrations.RunPython(copy_cart_css, migrations.RunPython.noop)]
