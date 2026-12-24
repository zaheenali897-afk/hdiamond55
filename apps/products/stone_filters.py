"""Shop filters for stones and styles, built on the shop's own attributes (Dashboard › Attributes).

Each filter is one attribute, e.g. “Gemstone” with the values Sapphire, Ruby … A product belongs to a value when the
value is ticked on the product (or on one of its active variations). Products where NOTHING is ticked for that
attribute yet are matched by their own text instead ("Lab-grown diamond" in Material, "Solitaire" in the name), so
existing products are found before they are ticked. As soon as something is ticked, only the ticks count.
"""
from dataclasses import dataclass

from django.db.models import Q

from .models import AttributeValue, Product, ProductVariation
from .shapes import products_with_shape

LABELS = {"best": "Best sellers", "new": "New", "sale": "On sale", "ready": "Ready to ship (in stock now)",
          "coloured": "Coloured stones", "gemstone": "Set with a gemstone"}


@dataclass(frozen=True)
class Group:
    param: str       # ?param=value-slug
    slug: str        # the attribute's slug (its name also counts, in case the slug was changed)
    title: str

    def owns(self, attribute):
        if self.param == "shape":
            return attribute.is_diamond_shape
        return attribute.slug == self.slug or attribute.name.lower() == self.title.lower()

    def values(self):
        q = (Q(attribute__is_diamond_shape=True) if self.param == "shape"
             else Q(attribute__slug=self.slug) | Q(attribute__name__iexact=self.title))
        return AttributeValue.objects.filter(q, attribute__is_active=True, is_active=True).order_by("sort_order", "id")


GROUPS = {g.param: g for g in [
    Group("shape", "diamond-shape", "Diamond shape"),
    Group("stone", "gemstone", "Gemstone"),
    Group("stone_colour", "stone-colour", "Stone colour"),
    Group("diamond", "diamond-type", "Diamond type"),
    Group("style", "setting-style", "Setting style"),
]}
STONE_PARAMS = ["stone", "stone_colour", "diamond", "style"]


def _ticked(**lookup):
    """Products that have such a value ticked, on the product itself or on an active variation."""
    own = {f"attributevalue__{k}": v for k, v in lookup.items()}
    varied = {f"attribute_values__{k}": v for k, v in lookup.items()}
    return Q(pk__in=Product.variation_values.through.objects.filter(**own).values("product_id")) | Q(
        pk__in=ProductVariation.objects.filter(is_active=True, **varied).values("product_id"))


def _text_match(param, value, siblings):
    """How a product without ticks shows that it belongs to `value` (None = it can't)."""
    word = value.value
    if param == "stone_colour":
        return None  # words such as "white" and "yellow" are nearly always the metal
    if param == "diamond":
        if "lab" in value.slug:
            return Q(material__icontains="lab")
        return (Q(material__icontains="natural") | Q(material__icontains="earth")) & ~Q(material__icontains="lab")
    if param == "stone":
        if value.slug == "emerald":  # in a name it is usually the emerald CUT: only the material counts
            return Q(material__icontains=word)
        found = Q(material__icontains=word) | Q(name__icontains=word)
    else:
        found = Q(name__icontains=word)
    for other in siblings:  # "Hidden Halo" is not "Halo", "Black Diamond" is not "Diamond"
        if other.pk != value.pk and word.lower() in other.value.lower():
            found &= ~Q(name__icontains=other.value)
    return found


def _match(param, chosen, siblings):
    """Condition: the product belongs to one of the `chosen` values of this filter."""
    found = _ticked(pk__in=[v.pk for v in chosen])
    text = Q(pk__in=[])
    for value in chosen:
        text |= _text_match(param, value, siblings) or Q(pk__in=[])
    return found | text & ~_ticked(attribute__in={v.attribute_id for v in chosen})


def apply_filter(qs, param, slug):
    """Products of `qs` with this value. An unknown value gives no products (never "everything")."""
    if param == "shape":
        return products_with_shape(qs, slug)
    siblings = list(GROUPS[param].values())
    chosen = [v for v in siblings if v.slug == slug]
    return qs.filter(_match(param, chosen, siblings)) if chosen else qs.none()


def apply_label(qs, label):
    if label == "ready":  # really in stock; “made to order” is not ready to ship
        return qs.filter(stock_quantity__gt=0)
    if label in {"coloured", "gemstone"}:
        param, leave_out = ("stone_colour", "white") if label == "coloured" else ("stone", "diamond")
        siblings = list(GROUPS[param].values())
        chosen = [v for v in siblings if v.slug != leave_out]
        return qs.filter(_match(param, chosen, siblings)) if chosen else qs.none()
    return qs
