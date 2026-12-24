"""What the homepage templates need: pictures (with their smaller copies), the items of each section and its CSS.

Used by the homepage and by every preview, so a preview is always the real thing."""
import copy

from django.core.files.storage import default_storage
from django.db.models import ImageField
from django.urls import reverse
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from apps.products.models import Category, Review

from ..models import FAQ, ContentCard, MediaAsset
from . import schema
from .documents import item_of_row, picture_names, row_position, shape_items
from .styles import css_of_homepage, css_of_section, root_of

LARGE = 1920


class Picture:
    """A stored picture by name. Empty = no picture."""

    def __init__(self, name, assets=None):
        self.name = name or ""
        self.asset = (assets or {}).get(self.name)

    def __bool__(self):
        return bool(self.name)

    @property
    def url(self):
        return default_storage.url(self.name) if self.name else ""

    def _copies(self):
        """[(width, url)] of the smaller copies, small to large."""
        variants = self.asset.variants if self.asset else {}
        return sorted((int(width), default_storage.url(name)) for width, name in variants.items())

    @property
    def srcset(self):
        return ", ".join(f"{url} {width}w" for width, url in self._copies())

    def up_to(self, width):
        """The smallest copy that is at least this wide, else the largest one, else the picture itself."""
        copies = self._copies()
        return next((url for w, url in copies if w >= width), copies[-1][1] if copies else self.url)


class Item:
    """One card, question, shape … for the templates: its fields as attributes."""

    def __init__(self, data, assets, marked):
        self.item_key, self.design = data["key"], data.get("design") or {}
        self.origin = data.get("origin") or {}
        for store, value in data["values"].items():
            setattr(self, store.split(":")[1], value)
        self.image = Picture(getattr(self, "image", ""), assets)
        self.image_mobile = Picture(getattr(self, "image_mobile", ""), assets)
        self.mark = item_mark(self.item_key, self.design, marked)

    @property
    def paragraphs(self):
        return [p.strip() for p in getattr(self, "text", "").split("\n\n") if p.strip()]


def item_mark(key, design, marked):
    """The attribute that ties an item to its own CSS (and, in the editor, to its panel)."""
    return format_html(' data-item="{}"', key) if design or marked else ""


def _live_items(section, cards, faqs):
    spec = schema.KINDS[section.kind].items
    if spec is None or spec.source == "products":
        return []
    if spec.source == "cards":
        return [item_of_row(row, spec) for row in cards.get(section.kind, [])]
    if spec.source == "faqs":
        return [item_of_row(row, spec) for row in faqs]
    if spec.source == "gallery":
        return [item_of_row(row, spec) for row in section.images.all()]
    stored = (section.extras or {}).get("items", [])
    return shape_items(stored) if spec.source == "shapes" else stored


def _category_items(items):
    """Items of the categories section; nothing chosen = the first six main categories."""
    active = Category.objects.filter(is_active=True)
    chosen = [i for i in items if getattr(i, "is_active", True)]
    if not items:
        return [_category_item(c) for c in active.filter(parent__isnull=True)[:6]]
    found = {c.pk: c for c in active.filter(pk__in=[i.category for i in chosen])}
    return [_category_item(found[i.category], i) for i in chosen if i.category in found]


def _category_item(category, item=None):
    text = category.description
    return {
        "title": (item and item.title) or category.name, "image": (item and item.image) or category.image,
        "text": (item and item.text) or (text if len(text) <= 90 else text[:89] + "…"),
        "url": (item and item.url) or reverse("products:category", args=[category.slug]), "mark": item.mark if item else "", "design": item.design if item else {}, "pk": category.pk}


def _review_items(section, items):
    """Approved reviews only: the chosen ones in their order, else the newest."""
    reviews = Review.objects.approved().select_related("product", "user")
    limit = (section.extras or {}).get("limit", 3)
    if items:
        found = {r.pk: r for r in reviews.filter(pk__in=[i.review for i in items])}
        return [{"review": found[i.review], "mark": i.mark} for i in items if i.review in found]
    if stars := (section.extras or {}).get("min_rating"):
        reviews = reviews.filter(rating__gte=int(stars))
    return [{"review": r, "mark": ""} for r in reviews.order_by("-review_date", "-created_at")[:limit]]


def _faq_groups(items):
    groups = []
    for key, title in FAQ.Group.choices:
        questions = [i for i in items if i.is_active and i.group == key]
        if questions:
            groups.append({"key": key, "title": title, "items": questions})
    return groups


def _shape_cards(items):
    shop = reverse("products:shop")
    out = []
    for i in items:
        if i.is_active and (i.title or i.origin or i.image):
            out.append({"title": i.title or i.origin.get("title", ""), "image": i.image or Picture(i.origin.get("image", "")), "text": i.text, "design": i.design,
                        "url": i.url or (f"{shop}?shape={i.origin['slug']}" if i.origin else ""), "mark": i.mark})
    return out


def _background_css(section, home, assets):
    """Smaller and separate phone versions of a hero picture, and of the section's background picture."""
    css, root = "", root_of(section)
    main = {"hero": getattr(home, "hero_image", None), "custom_hero": section.image}.get(section.kind)
    mobile = Picture((section.extras or {}).get("image_mobile", ""), assets)
    if section.kind in ("hero", "custom_hero"):
        own = Picture(main.name if main else "", assets)
        phone = mobile.up_to(828) if mobile else (own.up_to(828) if own.asset and own.asset.variants else "")
        if phone:
            css += f"@media (max-width:600px){{{root} .hero-image{{background-image:url('{phone}')!important}}}}"
    background = Picture(section.background_image.name if section.background_image else "", assets)
    if background.asset and background.asset.variants:
        css += f"@media (max-width:600px){{{root}{{background-image:url('{background.up_to(828)}')!important}}}}"
    return css


def prepare(sections, home, marked=False):
    """Give every section .items (for its template), .css and .pictures. Unsaved documents (documents.bind) are used
    when a section has them. Returns the CSS of the whole homepage."""
    kinds = {s.kind for s in sections}
    cards = {}
    if any(k in kinds and schema.KINDS[k].items and schema.KINDS[k].items.source == "cards" for k in schema.KINDS):
        for card in ContentCard.objects.filter(section__in=kinds):
            cards.setdefault(card.section, []).append(card)
    faqs = list(FAQ.objects.all()) if "faq" in kinds else []
    raw = {}
    names = {f.value_from_object(home).name for f in home._meta.fields if isinstance(f, ImageField)}
    for s in sections:
        raw[id(s)] = getattr(s, "bound_items", None)
        if raw[id(s)] is None:
            raw[id(s)] = _live_items(s, cards, faqs)
        names.update(picture_names([s.extras, raw[id(s)]]))
        names.update(f.name for f in (s.image, s.background_image) if f)
    names.discard("")
    names.discard(None)
    assets = {a.file.name: a for a in MediaAsset.objects.filter(file__in=names)} if names else {}
    for s in sections:
        s.design = row_position({"design": copy.deepcopy(s.design or {})})["design"]
        items = [Item(data, assets, marked) for data in raw[id(s)]]
        spec = schema.KINDS[s.kind].items
        source = spec.source if spec else ""
        styled = items
        if source == "products":
            styled = s.chosen_cards if getattr(s, "chosen_cards", None) is not None else list(s.cards())
            s.chosen_cards = styled
            for card in styled:
                card.item_key = getattr(card, "item_key", None) or str(card.pk)
                card.mark = item_mark(card.item_key, card.design, marked)
        blocks = [Item(data, assets, marked) for data in (s.extras or {}).get("blocks", [])]
        shown = [b for b in blocks if b.is_active]
        s.blocks_above, s.blocks_below = [b for b in shown if b.place == "above"], [b for b in shown if b.place != "above"]
        s.assets = assets
        s.css = mark_safe((css_of_section(s, styled, blocks) + _background_css(s, home, assets)).replace("</", "<\\/"))  # noqa: S308 — checked when saved
        s.items = {"shapes": lambda: _shape_cards(items), "categories": lambda: _category_items(items),
                   "reviews": lambda: _review_items(s, items), "faqs": lambda: _faq_groups(items)}.get(
                       source, lambda: [i for i in items if getattr(i, "is_active", True)])()
        s.animation = (s.design or {}).get("section", {}).get("animation", "")
    return mark_safe(css_of_homepage(home.design).replace("</", "<\\/"))  # noqa: S308 — built from checked values only
