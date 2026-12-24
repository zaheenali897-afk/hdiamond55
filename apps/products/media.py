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
        if variations is None:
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
    return {"default": default, "shared": parent or default, "colours": colours, "variations": by_variation}


def colour_options(product):
    """The colour dots of a product card: [{"name", "hex", "swatch", "image"}].

    Simple products: their metal colours. Variable products: the values of their swatch attribute (e.g. Metal Colour)."""
    media = product_media(product)
    first = media["default"][0]["src"] if media["default"] else ""
    options = []
    if product.is_variable:
        seen = set()
        for var in product.variations.all():
            if not var.is_active:
                continue
            for value in var.attribute_values.all():
                if value.attribute.display != "swatches" or value.pk in seen:
                    continue
                seen.add(value.pk)
                photos = media["colours"].get(colour_key(value.value))
                options.append({"name": value.value, "hex": value.colour or "#ddd",
                                "swatch": value.image.url if value.image else "",
                                "image": photos[0]["src"] if photos else first, "sort": value.sort_order})
        options.sort(key=lambda o: o["sort"])
    else:
        for c in product.metal_colours.all():
            if not c.is_active:
                continue
            photos = media["colours"].get(colour_key(c.name))
            options.append({"name": c.name, "hex": c.hex_code or "#ddd",
                            "swatch": c.swatch_image.url if c.swatch_image else "",
                            "image": photos[0]["src"] if photos else first})
    return options
