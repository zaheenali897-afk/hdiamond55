"""Diamond shapes are managed as an attribute (WooCommerce style): the attribute marked “Use as Diamond shapes”
(normally “Diamond Shape”) and its values with pictures.

The older “Diamond shapes” list (DiamondShape) and each product's single “Diamond shape” field are kept in the
database, untouched, and are copied into that attribute by `sync_diamond_shapes` (run by a migration, by
`setup_site` and by `import_original_products`). Copying again is safe: nothing is duplicated or overwritten.
"""
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.db.models import Q
from django.utils.text import slugify

SHAPE_ATTRIBUTE_NAME = "Diamond Shape"


def sync_diamond_shapes(Attribute, AttributeValue, DiamondShape, Product, align_order=False):
    """Copy every DiamondShape into the shape attribute (name, picture, order, on/off) and tick each product's
    shape as one of its attribute values. Model classes are passed in so a migration can use its own versions.
    align_order (first copy only): values that already existed take the order of the “Diamond shapes” list, so the
    homepage strip keeps the order of the original website.
    Returns (attribute, values created, products linked)."""
    attribute = Attribute.objects.filter(is_diamond_shape=True).order_by("sort_order", "pk").first()
    if attribute is None:
        attribute = Attribute.objects.filter(name__iexact=SHAPE_ATTRIBUTE_NAME).first() or \
            Attribute.objects.filter(name__iexact=SHAPE_ATTRIBUTE_NAME + "s").first()
        if attribute is None:
            if not DiamondShape.objects.exists():
                return None, 0, 0
            name, slug = SHAPE_ATTRIBUTE_NAME, slugify(SHAPE_ATTRIBUTE_NAME)
            while Attribute.objects.filter(slug=slug).exists():
                slug += "-1"
            attribute = Attribute.objects.create(name=name, slug=slug, display="buttons",
                                                 sort_order=Attribute.objects.count())
        attribute.is_diamond_shape = True
        attribute.save(update_fields=["is_diamond_shape"])
    created = linked = 0
    by_shape = {}
    for shape in DiamondShape.objects.order_by("sort_order", "pk"):
        values = AttributeValue.objects.filter(attribute=attribute)
        # by name, else by slug: a value renamed in the dashboard is still the same shape
        value = values.filter(value__iexact=shape.name).first() or \
            values.filter(slug=slugify(shape.name) or "shape").first()
        if value is None:
            slug, n = slugify(shape.name) or "shape", 2
            while AttributeValue.objects.filter(attribute=attribute, slug=slug).exists():
                slug, n = f"{slugify(shape.name)}-{n}", n + 1
            value = AttributeValue.objects.create(attribute=attribute, value=shape.name[:60], slug=slug,
                                                  sort_order=shape.sort_order, is_active=shape.is_active)
            created += 1
        elif align_order and value.sort_order != shape.sort_order:
            value.sort_order = shape.sort_order
            value.save(update_fields=["sort_order"])
        if not value.image:
            if shape.image:
                value.image.name = shape.image.name  # same file, no copy needed
                value.save(update_fields=["image"])
            elif getattr(shape, "image_file", ""):
                path = Path(settings.BASE_DIR) / "static" / "images" / shape.image_file
                if path.is_file():
                    with path.open("rb") as fh:
                        value.image.save(f"attributes/{path.name}", File(fh), save=True)
        by_shape[shape.pk] = value
    for product in Product.objects.filter(diamond_shape__isnull=False).only("pk", "diamond_shape_id"):
        value = by_shape.get(product.diamond_shape_id)
        if value and not product.variation_values.filter(pk=value.pk).exists():
            product.variation_values.add(value)
            linked += 1
    return attribute, created, linked


def shape_values():
    """Active diamond shapes for the homepage strip and the shop filter (attribute values, in order)."""
    from .models import AttributeValue, DiamondShape
    values = AttributeValue.objects.filter(attribute__is_diamond_shape=True, attribute__is_active=True,
                                           is_active=True).order_by("attribute__sort_order", "sort_order", "value")
    return list(values) or list(DiamondShape.objects.filter(is_active=True))  # before the first sync


def products_with_shape(qs, slug):
    """Shop filter: products whose shape (attribute value, a variation's value, or the old field) is `slug`."""
    return qs.filter(
        Q(variation_values__attribute__is_diamond_shape=True, variation_values__slug=slug)
        | Q(variations__is_active=True, variations__attribute_values__attribute__is_diamond_shape=True,
            variations__attribute_values__slug=slug)
        | Q(diamond_shape__slug=slug)).distinct()
