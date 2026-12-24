"""Which photos to show for a product, per metal colour and per variation (WooCommerce-style image switching).

Photos always come from what you uploaded — nothing is tinted or simulated:
- product gallery photos tagged with a metal colour (Products › edit › Images › "These new images show the colour")
- a variation's own image and gallery (Product data › Variations › Edit)
Untagged gallery photos are shared by every colour.

A variation shows: its own gallery when it has one; otherwise the product gallery photos of its colour, together with
the variation's own image. (One variation image never replaces the colour's gallery.)
"""
import re
from urllib.parse import unquote, urlsplit

from django.utils.text import slugify


def _item(file, alt):
    try:
        return {"src": file.url, "alt": alt}
    except ValueError:  # no file
        return None


def _items(files, alt):
    return [i for i in (_item(f, alt) for f in files) if i]


def colour_key(name):
    return (name or "").strip().lower()


def _unique(photos):
    seen, out = set(), []
    for p in photos:
        if p and p["src"] not in seen:
            seen.add(p["src"])
            out.append(p)
    return out


def _gallery_items(images, name):
    """Gallery rows as photos, with the alt text typed in the dashboard."""
    return [i for i in (_item(row.image, row.alt_text or name) for row in images) if i]


def _photo_name(photo):
    """The uploaded file's name without the "_a1B2c3D" Django adds when the name is taken: the same picture uploaded
    for the gallery and for a variation is recognised as one photo."""
    name = unquote(urlsplit(photo["src"]).path).rsplit("/", 1)[-1]
    return re.sub(r"_[A-Za-z0-9]{7}(?=\.[^.]+$)", "", name).lower()


def _with_colour_gallery(own, gallery, featured_src, colour_only):
    """The photos of a variation that has one image of its own, in a colour with product gallery photos.

    Colour is the only choice: the gallery keeps the dashboard's order (featured photo first) and the variation's image
    joins it unless it is already there. Other choices too (e.g. shape): the variation's image leads, because it is the
    picture of that exact combination."""
    rest = [p for p in gallery if _photo_name(p) != _photo_name(own)]
    if not colour_only:
        return [own] + rest
    if len(rest) < len(gallery):
        return gallery
    first = 1 if gallery[0]["src"] == featured_src else 0
    return gallery[:first] + [own] + gallery[first:]


def product_media(product, variations=None):
    """{"default": [...], "shared": [...], "colours": {colour name (lower case): [...]}, "variations": {id: [...]}}.

    - default: every gallery photo (used by product cards, unchanged).
    - shared: the parent product's own photos, not tied to one colour: featured photo, main image, untagged gallery.
      Shown on the product page before a colour is chosen, and as the fallback for a colour/variation with no photos,
      so a colour never shows another colour's photos.
    - untagged: the same without any colour photo (empty when every photo belongs to a colour).
    `variations` may be passed (already prefetched) to avoid extra queries."""
    images = list(product.images.all())
    shared = [i for i in images if i.metal_colour_id is None]
    main = _items([product.main_image], product.name) if product.main_image else []
    default = _gallery_items(images, product.name) or main
    featured = next((i for i in images if i.is_featured), None)
    # A featured photo tagged to a metal colour belongs to that colour only; do not leak it
    # into the shared gallery for every other colour.
    featured_shared = featured if featured and featured.metal_colour_id is None else None
    parent = _unique(_gallery_items([featured_shared] if featured_shared else [], product.name) + main
                     + _gallery_items(shared, product.name))

    colours = {}
    tagged = {}
    for img in images:
        if img.metal_colour_id:
            tagged.setdefault(colour_key(img.metal_colour.name), []).append(img)
    for name, rows in tagged.items():
        colours[name] = _gallery_items(rows + shared, product.name)

    by_variation = {}
    if product.is_variable:
        if variations is None and "variations" in getattr(product, "_prefetched_objects_cache", {}):
            variations = [v for v in product.variations.all() if v.is_active]
        elif variations is None:
            variations = product.variations.filter(is_active=True).prefetch_related(
                "attribute_values__attribute", "gallery_images")
        featured_src = default[0]["src"] if featured and default else None
        for var in variations:
            photos = _items(var.gallery, var.display_name or product.name)
            if photos:
                values = list(var.attribute_values.all())
                tagged_colour = next((k for k in (colour_key(v.value) for v in values) if k in tagged), None)
                if tagged_colour and colours[tagged_colour] and len(photos) == 1:
                    photos = _with_colour_gallery(photos[0], colours[tagged_colour], featured_src, len(values) == 1)
                by_variation[var.pk] = photos
                # A colour without its own tagged photos uses the photos of its first variation.
                for value in values:
                    if value.attribute.display == "swatches":
                        colours.setdefault(colour_key(value.value), photos)
    if not default and colours:  # only colour photos (e.g. variation galleries): start with the first colour's
        default = next(iter(colours.values()))
    # "shared" may fall back to colour photos when nothing else exists; "untagged" never does.
    return {"default": default, "shared": parent or default, "untagged": parent, "colours": colours,
            "variations": by_variation}


def colour_slug(name):
    """The colour as it appears in a product link: ?colour=18k-rose-gold"""
    return slugify(name or "")


def product_colours(product):
    """The metal colours a customer can choose for a simple product (for a variable product: its ticked colours).

    The dashboard's gallery colour selector tags ProductImage rows. Those tags count as available colours too, even
    if the separate Metal colours list was not filled in."""
    colours = [c for c in product.metal_colours.all() if c.is_active]
    if not product.is_variable:
        known = {c.pk for c in colours}
        for image in product.images.all():
            colour = image.metal_colour
            if colour and colour.is_active and colour.pk not in known:
                colours.append(colour)
                known.add(colour.pk)
        colours.sort(key=lambda c: (c.sort_order, c.name.casefold()))
    return colours


def colour_photos(name, media, variations=()):
    """The photos of one colour, exactly as the product page shows them after that colour is chosen: those of the
    variation when colour is its only choice, else the colour's gallery, else the shared photos. Never the photos of
    another colour."""
    key = colour_key(name)
    for var in variations:
        values = list(var.attribute_values.all())
        if var.pk in media["variations"] and len(values) == 1 and colour_key(values[0].value) == key:
            return media["variations"][var.pk]
    return media["colours"].get(key) or media["untagged"]


def colour_options(product, media=None):
    """The colour dots of a product card, in order:
    [{"name", "slug", "hex", "swatch", "photos": [...], "image": first photo, "colour_id"}].

    Simple products: their metal colours. Variable products: the values of their swatch attribute (e.g. Metal Colour).
    "colour_id" is what a simple product's Quick add button puts in the bag."""
    media = media or product_media(product)
    options = []

    def add(name, hex_code, swatch, sort, photos, colour_id=""):
        options.append({"name": name, "slug": colour_slug(name), "hex": hex_code or "#ddd",
                        "swatch": swatch.url if swatch else "", "photos": photos,
                        "image": photos[0]["src"] if photos else "", "colour_id": colour_id, "sort": sort})

    if product.is_variable:
        seen = set()
        active = [v for v in product.variations.all() if v.is_active]
        for var in active:
            for value in var.attribute_values.all():
                if value.attribute.display != "swatches" or value.pk in seen:
                    continue
                seen.add(value.pk)
                add(value.value, value.colour, value.image, value.sort_order, colour_photos(value.value, media, active))
        options.sort(key=lambda o: o["sort"])
    else:
        for c in product_colours(product):
            add(c.name, c.hex_code, c.swatch_image, 0, colour_photos(c.name, media), c.pk)
    return options


def starting_colour(product, options, picture_url=""):
    """Which dot is selected before the customer clicks: the colour whose photo the card shows, else the product's
    default colour, else the first one."""
    if picture_url:
        shown = _photo_name({"src": picture_url})
        for option in options:
            if any(_photo_name(p) == shown for p in option["photos"]):
                return option
    default = colour_key(product.default_colour.name) if product.default_colour_id else None
    return next((o for o in options if colour_key(o["name"]) == default), options[0] if options else None)
