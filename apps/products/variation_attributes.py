"""The ready-made attributes that variable products vary on: "Metal Colour" (swatches) and "Ring Size" (dropdown).

Why this exists: earlier versions only created them when the site had NO attributes at all. The "Diamond Shape"
attribute (migration 0012) is created first, so "Metal Colour" and "Ring Size" were never made, and there was no
colour to build Rose Gold / White Gold variations from.

This helper adds only what is missing and never changes or deletes anything you have set up. It works with both
real models and the historical models of a migration (pass the model classes in).
"""
from django.utils.text import slugify


def _unique_slug(Model, base, **scope):
    base = slugify(base)[:60] or "item"
    slug, n = base, 2
    while Model.objects.filter(slug=slug, **scope).exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


def ensure_variation_attributes(Attribute, AttributeValue, MetalColour, RingSize):
    """Create "Metal Colour" from your metal colours and "Ring Size" from your ring sizes when they are missing.
    Returns the names of the attributes created."""
    created = []
    colours = list(MetalColour.objects.filter(is_active=True).order_by("sort_order", "name"))
    has_colour = (Attribute.objects.filter(display="swatches").exists()
                  or Attribute.objects.filter(name__iexact="Metal Colour").exists())
    if colours and not has_colour:
        attribute = Attribute.objects.create(name="Metal Colour", slug=_unique_slug(Attribute, "metal-colour"),
                                             display="swatches", sort_order=0)
        for i, c in enumerate(colours):
            AttributeValue.objects.create(
                attribute=attribute, value=c.name[:60], slug=_unique_slug(AttributeValue, c.name, attribute=attribute),
                colour=c.hex_code or "", image=c.swatch_image.name if c.swatch_image else "", sort_order=i)
        created.append(attribute.name)

    sizes = list(RingSize.objects.filter(is_active=True).order_by("sort_order", "name"))
    if sizes and not Attribute.objects.filter(name__iexact="Ring Size").exists():
        attribute = Attribute.objects.create(name="Ring Size", slug=_unique_slug(Attribute, "ring-size"),
                                             display="dropdown", sort_order=Attribute.objects.count())
        for i, s in enumerate(sizes):
            AttributeValue.objects.create(
                attribute=attribute, value=s.name[:60], slug=_unique_slug(AttributeValue, s.name, attribute=attribute),
                sort_order=i)
        created.append(attribute.name)
    return created
