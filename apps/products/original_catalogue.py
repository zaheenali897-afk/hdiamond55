"""
Reads the product cards in your ORIGINAL index.html and singleproduct.html (folder original-site/) and turns
them into product descriptions for `import_original_products`.

Rules (so nothing is invented):
- Cards with the same text, price and gallery are ONE product. Your index.html shows each product four times;
  those repeats are not separate products.
- Every value comes from the HTML. When the HTML doesn't give something (for example a SKU or ring sizes for
  the Valeria ring), it is left empty and can be filled in from the dashboard. The only exception is the
  SKU, which is required: a product without one in the HTML gets a clearly marked placeholder.
- singleproduct.html is matched to its card by name and adds the details it shows (SKU, description,
  metals, delivery time, diamond shape, ring sizes, gallery).
"""
import html as htmllib
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

CARD_LAYOUTS = [
    # section title in the HTML, card class, main image, swatches, gallery, text, price block
    ("Engagement favourites", "product", "main-image", "color", "small-image", "content", "text"),
    ("Fresh from London", "product-gallery", "main-image2", "color2", "small-image2", "content2", "text2"),
]
SWATCH_COLOURS = {  # swatch file in the HTML -> metal colour (same mapping setup_site uses)
    "gold (1).png": "18K Yellow Gold", "rose-gold.png": "18K Rose Gold", "silver.png": "18K White Gold",
}
WORD_COLOURS = {"yellow": "18K Yellow Gold", "rose": "18K Rose Gold", "white": "18K White Gold"}


@dataclass
class OriginalProduct:
    key: str
    name: str
    sku: str
    sku_from_html: bool
    section: str
    card_count: int
    short_description: str
    description: str = ""
    price: Decimal = None
    price_prefix: str = ""
    price_note: str = ""
    metal_colours: list = field(default_factory=list)
    default_colour: str = ""
    ring_sizes: list = field(default_factory=list)
    diamond_shape: str = ""
    delivery_time: str = ""
    category: str = "Engagement Rings"
    main_image: str = ""
    card_images: list = field(default_factory=list)
    card_mains: list = field(default_factory=list)  # main photo of every card, in page order (repeats kept)
    gallery: list = field(default_factory=list)
    is_featured: bool = False
    is_new_arrival: bool = False
    notes: list = field(default_factory=list)


def _text(fragment):
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def _inner(block, cls):
    m = re.search(r'<div class="%s">(.*?)</div>' % re.escape(cls), block, re.S)
    return m.group(1) if m else ""


def _srcs(fragment):
    return re.findall(r'src="([^"]+)"', fragment)


def _price(text):
    m = re.search(r"(from\s*)?£\s*([\d,]+(?:\.\d{1,2})?)", text, re.I)
    if not m:
        return None, ""
    return Decimal(m.group(2).replace(",", "")), ("from" if m.group(1) else "")


def _name_from_card(text):
    """'The Amelina Solitaire engagement ring in …' -> 'Amelina Solitaire Engagement Ring'."""
    m = re.match(r"(?:The\s+)?(.+?)\s+(engagement ring|wedding ring|ring|pendant|bracelet|earrings?)\b", text, re.I)
    if not m:
        return text.rstrip(".")
    return f"{m.group(1)} {m.group(2).title()}"


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def parse_cards(index_html):
    cards = []
    for section, cls, main, colour, small, content, text in CARD_LAYOUTS:
        pattern = r'<div class="%s">(.*?<div class="%s">.*?</div>)\s*</div>' % (re.escape(cls), re.escape(text))
        for m in re.finditer(pattern, index_html, re.S):
            block = m.group(0)
            cards.append({
                "section": section,
                "main": (_srcs(_inner(block, main)) or [""])[0],
                "swatches": _srcs(_inner(block, colour)),
                "gallery": _srcs(_inner(block, small)),
                "text": _text(_inner(block, content)),
                "price_text": _text(_inner(block, text)),
            })
    return cards


def parse_detail(detail_html):
    """The product shown on singleproduct.html."""
    content = re.search(r'<div class="product-content">(.*)</div>\s*</div>\s*(?:<footer|$)', detail_html, re.S)
    body = content.group(1) if content else detail_html
    specs = {}
    for li in re.findall(r"<li>\s*<pi>(.*?)</pi>(.*?)</li>", body, re.S):
        specs[_text(li[0]).lower()] = _text(li[1])
    shape = re.search(r"Diamond Shape\s*:\s*([A-Za-z]+)", body)
    select = re.search(r"<select[^>]*>(.*?)</select>", body, re.S)
    sizes = []
    if select:
        for value, label in re.findall(r'<option value="([^"]*)">(.*?)</option>', select.group(1), re.S):
            label = _text(label)
            # The first option is a prompt and "I don't know" is not a size.
            if value and re.fullmatch(r"[A-Z](?: 1/2)?", label):
                sizes.append(label)
    image_div = re.search(r'<div class="image">(.*?)</div>\s*<div class="product-content">', detail_html, re.S)
    images = image_div.group(1) if image_div else ""
    return {
        "name": _text((re.search(r"<h1>(.*?)</h1>", body, re.S) or [None, ""])[1]),
        "price_text": _text((re.search(r"<price>(.*?)</price>", body, re.S) or [None, ""])[1]),
        "description": [_text(p) for p in re.findall(r"<p>(.*?)</p>", body, re.S)][:1],
        "note": _text((re.search(r"<pan>(.*?)</pan>", body, re.S) or [None, ""])[1]),
        "specs": specs,
        "shape": shape.group(1).title() if shape else "",
        "sizes": sizes,
        "main": (_srcs(_inner(images, "main-image")) or [""])[0],
        "gallery": _srcs(_inner(images, "small-image")),
        "swatches": _srcs(_inner(body, "color3")),
    }


def build_catalogue(index_html, detail_html):
    cards = parse_cards(index_html)
    detail = parse_detail(detail_html)
    groups = {}
    for card in cards:  # identical text + price + gallery = the same product shown again
        groups.setdefault((card["text"], card["price_text"], tuple(card["gallery"])), []).append(card)
    products = []
    for (text, price_text, gallery), group in groups.items():
        first = group[0]
        name = _name_from_card(text)
        price, prefix = _price(price_text)
        note = re.sub(r"(from\s*)?£\s*[\d,.]+", "", price_text, flags=re.I).strip()
        colours = []
        for f in first["swatches"]:
            if SWATCH_COLOURS.get(f) and SWATCH_COLOURS[f] not in colours:
                colours.append(SWATCH_COLOURS[f])
        default = next((c for w, c in WORD_COLOURS.items() if re.search(rf"\b{w} gold\b", text, re.I)), "")
        shape = (re.search(r"with an? (\w+) diamond", text, re.I) or [None, ""])[1].title()
        p = OriginalProduct(
            key=_slug(name), name=name, sku="", sku_from_html=False, section=first["section"], card_count=len(group),
            short_description=text, price=price, price_prefix=prefix, price_note=note, metal_colours=colours,
            default_colour=default, diamond_shape=shape, card_images=sorted({c["main"] for c in group if c["main"]},
                                                                            key=[c["main"] for c in group].index),
            gallery=list(gallery), is_featured=first["section"] == "Engagement favourites",
            is_new_arrival=first["section"] == "Fresh from London")
        p.card_mains = [c["main"] for c in group]
        p.main_image = p.card_images[0] if p.card_images else ""
        if detail["name"] and _slug(detail["name"]) == p.key:  # singleproduct.html is this product's page
            dp, dprefix = _price(detail["price_text"])
            p.price = dp or p.price
            p.description = "\n\n".join(x for x in detail["description"] + [detail["note"]] if x)
            p.sku = detail["specs"].get("sku", "")
            p.sku_from_html = bool(p.sku)
            p.delivery_time = detail["specs"].get("delivery", "")
            available = detail["specs"].get("available in", "")
            listed = [c for w, c in WORD_COLOURS.items() if re.search(rf"\b{w} gold\b", available, re.I)]
            if listed:
                p.metal_colours = [c for c in p.metal_colours if c in listed] + \
                                  [c for c in listed if c not in p.metal_colours]
            p.diamond_shape = detail["shape"] or p.diamond_shape
            p.ring_sizes = detail["sizes"]
            if detail["main"]:
                p.main_image = detail["main"]
            p.gallery = detail["gallery"] or p.gallery
            p.notes.append("Details from singleproduct.html (SKU, description, metals, delivery, shape, ring sizes).")
        if not p.sku:
            p.sku = "HD-" + re.sub(r"-(engagement|wedding)-ring$|-ring$", "", p.key).upper()[:50]
            p.notes.append(f"The HTML has no SKU for this product: placeholder SKU {p.sku} (change it in the dashboard).")
        if not p.ring_sizes:
            p.notes.append("The HTML lists no ring sizes for this product: add them in the dashboard if needed.")
        if detail["gallery"] and p.gallery == detail["gallery"] and not p.sku_from_html:
            p.notes.append("Its cards in index.html reuse the same gallery photos as the product on singleproduct.html "
                           "(005-ROUND). They are kept as in your HTML; replace them when you have this ring's own photos.")
        if len(p.card_images) > 1:
            p.notes.append(f"Shown {len(group)} times in index.html with different main pictures "
                           f"({', '.join(p.card_images)}); imported once.")
        products.append(p)
    return products


def load_catalogue(folder):
    folder = Path(folder)
    return build_catalogue((folder / "index.html").read_text(encoding="utf-8"),
                           (folder / "singleproduct.html").read_text(encoding="utf-8"))
