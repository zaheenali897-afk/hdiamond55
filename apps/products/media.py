"""Which photos to show for a product, per metal colour and per variation (WooCommerce-style image switching).

Photos always come from what you uploaded — nothing is tinted or simulated:
- product gallery photos tagged with a metal colour (Products › edit › Images › "These new images show the colour")
- a variation's own image and gallery (Product data › Variations › Edit)
Untagged gallery photos are shared by every colour.
"""


def _item(file, alt):
    try:
        return {"src": file.url, "alt": alt}
    except ValueError:  # no file
        return None


def _items(files, alt):
    return [i for i in (_item(f, alt) for f in files) if i]


def colour_key(name):
    return (name or "").strip().lower()


def is_colour_attribute(attribute):
    """Recognise colour attributes even when the storefront renders them as a dropdown."""
    name = f"{getattr(attribute, 'slug', '')} {getattr(attribute, 'name', '')}".lower()
    return "colour" in name or "color" in name


def _unique(photos):
    seen, out = set(), []
    for p in photos:
        if p and p["src"] not in seen:
            seen.add(p["src"])
            out.append(p)
    return out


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
    default = _items([i.image for i in images], product.name) or main
    featured = next((i for i in images if i.is_featured), None)
    parent = _unique(_items([featured.image] if featured else [], product.name) + main
                     + _items([i.image for i in shared], product.name))

    colours = {}
    tagged = {}
    for img in images:
        if img.metal_colour_id:
            tagged.setdefault(colour_key(img.metal_colour.name), []).append(img.image)
    for name, files in tagged.items():
        colours[name] = _items(files + [i.image for i in shared], product.name)

    by_variation = {}
    if product.is_variable:
        if variations is None:
            variations = product.variations.filter(is_active=True).prefetch_related(
                "attribute_values__attribute", "gallery_images")
        for var in variations:
            photos = _items(var.gallery, var.display_name or product.name)
            if photos:
                by_variation[var.pk] = photos
                # A colour without its own tagged photos uses the photos of its first variation.
                for value in var.attribute_values.all():
                    if is_colour_attribute(value.attribute):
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
