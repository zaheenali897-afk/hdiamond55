"""The product cards of the homepage: which products a section shows and what each card needs.

Everything is read from the products themselves (name, price, colours, photos), so a change in the dashboard shows
on the homepage straight away. Used by the homepage and by the preview in Dashboard › Homepage management."""
from django.db.models import Exists, OuterRef, Q

from apps.products.media import colour_options, product_media, starting_colour
from apps.products.models import Product, ProductVariation

from .models import HomeSection

PREFETCH = ("metal_colours", "images__metal_colour", "ring_sizes", "stone_options",
            "variations__attribute_values__attribute", "variations__gallery_images")
FEW_THUMBS = 4  # “Additional product images” switched off


def ready_to_ship():
    """Products (or variations) that are in stock now, not only made to order."""
    in_stock = ProductVariation.objects.filter(product=OuterRef("pk"), is_active=True, stock_quantity__gt=0).exclude(
        availability=ProductVariation.Availability.UNAVAILABLE)
    return Product.objects.active().filter(
        Q(product_type=Product.ProductType.SIMPLE, stock_quantity__gt=0)
        | (Q(product_type=Product.ProductType.VARIABLE) & Q(Exists(in_stock))))


def automatic_products(source, category=None):
    """Products for a section without chosen cards."""
    products, S = Product.objects.active(), HomeSection.Source
    if source == S.CATEGORY:
        return products.filter(Q(category=category) | Q(category__parent=category)) if category else products.none()
    if source == S.READY_TO_SHIP:
        return ready_to_ship()
    flag = {S.FEATURED: "is_featured", S.NEW_ARRIVALS: "is_new_arrival", S.BEST_SELLERS: "is_best_seller"}.get(source)
    return products.filter(**{flag: True}) if flag else products.none()


def row_settings(section, home):
    """(source, category, number of cards). The two original rows keep theirs in HomePage."""
    prefix = HomeSection.PRODUCT_ROWS.get(section.kind)
    if not prefix:
        return section.source, section.category, section.product_limit or 4
    category = getattr(home, f"{prefix}_category")
    S = HomeSection.Source
    source = S.CATEGORY if category else (S.FEATURED if section.kind == "favourites" else S.NEW_ARRIVALS)
    return source, category, getattr(home, f"{prefix}_limit") or 4


def _product_info(product):
    """What every card of this product shares (worked out once per page, however many cards show the product)."""
    media = product_media(product)
    needs_choice = product.is_variable or product.ring_sizes.exists() or product.stone_options.exists()
    return {"media": media, "options": colour_options(product, media),
            "quick_add": not needs_choice and product.in_stock}


def product_card(product, info, picture=None, text="", colour_order="", all_photos=True):
    options = info["options"]
    names = [n.strip().lower() for n in colour_order.split(",") if n.strip()]
    if names:  # the card's own dot order (e.g. gold, silver, rose as in the original HTML)
        by_name = {o["name"].lower(): o for o in options}
        options = [by_name[n] for n in names if n in by_name]
    picture = picture or product.display_image
    colour = starting_colour(product, options, picture.url if picture else "")
    # The product page opens in its default colour; a card showing another colour says so in its link.
    default = starting_colour(product, info["options"])
    url = product.get_absolute_url()
    if colour and default and colour["slug"] != default["slug"]:
        url += f"?colour={colour['slug']}"
    photos = colour["photos"] if colour and colour["photos"] else info["media"]["default"]
    return {
        "product": product,
        "url": url,
        "picture": picture,
        "text": text or product.short_description or product.name,
        "options": options,
        "selected": colour["slug"] if colour else "",
        "thumbs": photos if all_photos else photos[:FEW_THUMBS],
        "quick_add": info["quick_add"],
        "quick_colour": colour["colour_id"] if colour else "",
    }


def fill_product_sections(sections, home):
    """Give every product section its cards (`section.row`) and return the photos of each product's colours for
    product-cards.js: {product id: {colour slug: [{"src", "alt"}]}}.

    `section.chosen_cards`, when set, replaces the saved cards (the preview of unsaved changes)."""
    rows, product_ids = [], set()
    for section in sections:
        if not section.shows_products:
            continue
        source, category, limit = row_settings(section, home)
        cards = getattr(section, "chosen_cards", None)
        if cards is None:
            cards = section.cards()
        cards = [c for c in cards if c.is_active]
        rows.append((section, source, category, limit, cards))
        product_ids.update(c.product_id for c in cards)
    # Hidden products (and variable products without variations) are never shown, even when they are chosen.
    products = {p.pk: p for p in Product.objects.active().filter(pk__in=product_ids)
                .select_related("default_colour").prefetch_related(*PREFETCH)} if product_ids else {}
    info, card_media = {}, {}

    def build(section, product, **own):
        if product.pk not in info:
            info[product.pk] = _product_info(product)
            card_media[str(product.pk)] = {o["slug"]: o["photos"] for o in info[product.pk]["options"]}
        return product_card(product, info[product.pk], all_photos=section.show_extra_images, **own)

    for section, source, category, limit, cards in rows:
        section.row = [{**build(section, products[c.product_id], picture=c.image or None, text=c.text,
                                colour_order=c.swatch_colours), "mark": getattr(c, "mark", "")}
                       for c in [c for c in cards if c.product_id in products][:limit]]
        if not section.row:
            for p in automatic_products(source, category).select_related("default_colour") \
                    .prefetch_related(*PREFETCH)[:limit]:
                section.row.append(build(section, products.setdefault(p.pk, p)))
    return card_media
