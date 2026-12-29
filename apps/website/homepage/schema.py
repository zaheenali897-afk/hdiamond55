"""What can be edited in each homepage section. This is the only place that knows it: the editor's form, the checks when
saving (documents.py) and the CSS (styles.py) are all made from these definitions.

A section has ELEMENTS (heading, picture, button…), each with
- content fields: where a value is stored is written in front of its name:
      home:hero_heading   a field of HomePage (the texts of the original sections)
      section:heading     a field of HomeSection (sections you add, and settings such as the background)
      extras:image_alt    HomeSection.extras, for everything that has no field of its own
      site:phone          a field of SiteSettings (header and footer: parts of every page, see the end of KINDS)
- a design kind (text, picture, button, card…): the controls of STYLE, applied to its CSS selector.

ITEMS are the repeated parts: cards, products, questions. Each has its own design: nothing is shared between two of them.
"""
from dataclasses import dataclass

from ..models import FAQ, HomePage, HomeSection, SiteSettings

# Fonts that the website loads itself.
FONTS = {
    "montserrat": ("Montserrat", "'Montserrat', sans-serif"),
    "garamond": ("EB Garamond", "'EB Garamond', Georgia, serif"),
    "playfair": ("Playfair Display", "'Playfair Display', Georgia, serif"),
    "georgia": ("Georgia", "Georgia, 'Times New Roman', serif"),
    "poppins": ("Poppins", "'Poppins', sans-serif"),
    "roboto": ("Roboto", "'Roboto', sans-serif"),
}
LINE_ICONS = {"line-return": "Returns", "line-shield": "Shield", "line-medal": "Medal", "line-truck": "Delivery",
              "line-heart": "Heart", "line-resize": "Resize", "line-gift": "Gift", "line-diamond": "Diamond"}
ICONS = {
    "fa-regular fa-calendar-days": "Calendar", "fa-solid fa-arrow-right": "Arrow", "fa-regular fa-gem": "Gem",
    "fa-solid fa-ring": "Ring", "fa-regular fa-heart": "Heart (outline)", "fa-regular fa-star": "Star",
    "fa-solid fa-location-dot": "Location", "fa-solid fa-phone": "Phone", "fa-regular fa-envelope": "Envelope",
    "fa-brands fa-whatsapp": "WhatsApp", "fa-solid fa-bag-shopping": "Shopping bag", "fa-solid fa-truck-fast": "Fast delivery",
    "fa-solid fa-award": "Award", "fa-solid fa-certificate": "Certificate", "fa-solid fa-shield-halved": "Shield (solid)",
    "fa-solid fa-hammer": "Hammer", "fa-solid fa-pen-ruler": "Design", "fa-regular fa-comments": "Talk",
    "fa-solid fa-magnifying-glass": "Magnifying glass", "fa-regular fa-clock": "Clock", "fa-solid fa-gift": "Gift (solid)",
}


# --------------------------------------------------------------------------
# Design controls. (name, label, type, options). "dev": True = its own value for computers, tablets and phones.
# --------------------------------------------------------------------------
def _num(name, label, lo, hi, unit="px", step=1, dev=False, **more):
    return {"name": name, "label": label, "type": "number", "min": lo, "max": hi, "unit": unit, "step": step, "dev": dev, **more}


def _pick(name, label, choices, dev=False, **more):
    return {"name": name, "label": label, "type": "select", "choices": choices, "dev": dev, **more}


def _colour(name, label, **more):
    return {"name": name, "label": label, "type": "colour", "dev": False, **more}


def _switch(name, label, **more):
    return {"name": name, "label": label, "type": "bool", "dev": False, **more}


WEIGHTS = [(str(w), n) for w, n in ((300, "Light"), (400, "Normal"), (500, "Medium"), (600, "Semi-bold"), (700, "Bold"), (800, "Extra bold"))]
ALIGN = [("left", "Left"), ("center", "Centre"), ("right", "Right")]
SHADOWS = [("none", "No shadow"), ("soft", "Soft"), ("medium", "Medium"), ("strong", "Strong")]

def _group(name, *controls):
    return [{**c, "group": name} for c in controls]


def _sides(kind, label, lo, hi, skip=""):
    """Four values around an element, drawn as one small square of fields."""
    return [_num(f"{kind}{side}", f"{label}: {name}", lo, hi, dev=True, sides=label)
            for side, name in (("t", "top"), ("r", "right"), ("b", "bottom"), ("l", "left")) if side not in skip]


FONT = _pick("font", "Font", [(k, v[0]) for k, v in FONTS.items()])
CASE = _pick("case", "Letters", [("none", "As typed"), ("uppercase", "CAPITALS"), ("capitalize", "Each Word Capitalised")])
MARGIN, PADDING = _sides("m", "Space outside", -200, 300), _sides("p", "Space inside", 0, 200)
BORDER = (_colour("border_colour", "Border colour"), _num("border", "Border width", 0, 30), _num("radius", "Rounded corners", 0, 300))
SHADOW = _pick("shadow", "Shadow", SHADOWS)
OPACITY = _num("opacity", "Opacity", 5, 100, "%")
DIRECTIONS = [("to bottom", "Downwards"), ("to right", "To the right"), ("135deg", "Diagonal, down"), ("45deg", "Diagonal, up"), ("circle", "From the middle")]
GRADIENT = (_colour("bg2", "Second colour (gradient)", help="Runs from the background colour to this one."), _pick("bg_direction", "Gradient direction", DIRECTIONS))
BG_PICTURE = (
    _pick("bg_position", "Background picture: position", [("center", "Middle"), ("top", "Top"), ("bottom", "Bottom"), ("left", "Left"), ("right", "Right")]),
    _pick("bg_size", "Background picture: size", [("cover", "Fill the space"), ("contain", "Whole picture"), ("auto", "Original size")]),
    _pick("bg_repeat", "Background picture: repeat", [("no-repeat", "Don't repeat"), ("repeat", "Repeat"), ("repeat-x", "Across"), ("repeat-y", "Down")]))
HIDE = _group("Show on", _switch("hide_d", "Hide on computers"), _switch("hide_t", "Hide on tablets"), _switch("hide_m", "Hide on phones"))

_PICTURE = {
    "size": (_num("width", "Width", 5, 100, "%", dev=True), _num("height", "Height", 40, 1000, dev=True)),
    "aspect": (_pick("aspect", "Shape", [("1/1", "Square"), ("4/3", "Landscape 4:3"), ("3/2", "Landscape 3:2"), ("16/9", "Wide 16:9"),
                                          ("3/4", "Portrait 3:4"), ("2/3", "Portrait 2:3")], dev=True, help="Instead of a height."),),
    "fit": (_pick("fit", "Picture size", [("cover", "Fill the space (may crop)"), ("contain", "Show the whole picture"), ("fill", "Stretch")]),
            {"name": "focus", "label": "Focal point", "type": "focus", "dev": False, "help": "The part of the picture that stays in view when it is cropped."}),
    "place": (_pick("align", "Position", ALIGN, dev=True, help="For a picture that is narrower than its place."),),
    "bg": _group("Background", _colour("bg", "Background colour", help="Behind the picture. A photo that fills its space covers it: use “Remove white background” above, “Show the whole picture”, or some space inside.")),
    "rest": [*_group("Border", *BORDER), *_group("Effects", SHADOW, OPACITY, _pick("hover", "Mouse over", [
        ("none", "No effect"), ("zoom", "Zoom in"), ("fade", "Fade slightly"), ("bright", "Brighten")])), *HIDE]}
_BUTTON = (
    _colour("bg", "Background"), _colour("colour", "Text colour"), _colour("hover_bg", "Background on mouse over"), _colour("hover_colour", "Text on mouse over"))
_ROW_ALIGN = _pick("align", "Position", [*ALIGN, ("full", "Full width")], dev=True)


_BAR_BACKGROUND = _group("Background", _colour("bg", "Background colour"), *GRADIENT, {"name": "bg_image", "label": "Background picture", "type": "image", "dev": False}, *BG_PICTURE)
_LINES = _group("Border", _colour("line_colour", "Colour of the lines"), _num("line_top", "Line above", 0, 20), _num("line_bottom", "Line below", 0, 20))


def _type(*more):
    """Text in a row beside others: like "text", without a position."""
    return [*_group("Text style", FONT, _num("size", "Size", 8, 60, dev=True), _pick("weight", "Weight", WEIGHTS), _colour("colour", "Colour"), *more,
                    _num("line", "Line height", 0.8, 3, "×", 0.05), _num("letter", "Letter spacing", -3, 20, step=0.1), CASE,
                    _pick("italic", "Slant", [("normal", "Upright"), ("italic", "Italic")])),
            *_group("Spacing", *MARGIN, *PADDING), *_group("Background", _colour("bg", "Background colour")), *_group("Border", *BORDER), *HIDE]


def _tool(*label):
    return [*_group("Icon", _colour("colour", "Colour"), _colour("hover_colour", "Colour on mouse over"), _num("size", "Icon size", 8, 60, dev=True)),
            *label, *_group("Spacing", *MARGIN), *HIDE]


def _button(*align):
    return [*_group("Colours", *_BUTTON),
            *_group("Text", FONT, _num("size", "Text size", 8, 40, dev=True), _pick("weight", "Text weight", WEIGHTS), CASE,
                    _num("letter", "Letter spacing", -3, 20, step=0.1)),
            *_group("Size", _num("width", "Width", 60, 700, dev=True), _num("height", "Height", 24, 120, dev=True), *align),
            *_group("Spacing", _num("pad_y", "Space above and below the text", 0, 40, dev=True), _num("pad_x", "Space beside the text", 0, 100, dev=True), *MARGIN),
            *_group("Border", *BORDER, _colour("hover_border", "Border colour on mouse over")),
            *_group("Effects", SHADOW, _pick("hover", "Mouse-over animation", [("none", "No effect"), ("lift", "Lift"), ("grow", "Grow"), ("shine", "Soft shadow")])), *HIDE]


STYLE = {
    "text": [
        *_group("Text style", FONT, _num("size", "Size", 8, 120, dev=True), _pick("weight", "Weight", WEIGHTS), _colour("colour", "Colour"),
                _num("line", "Line height", 0.8, 3, "×", 0.05), _num("letter", "Letter spacing", -3, 20, step=0.1),
                _pick("align", "Alignment", ALIGN, dev=True), CASE, _pick("italic", "Slant", [("normal", "Upright"), ("italic", "Italic")])),
        *_group("Spacing", _num("gap_after", "Space below", 0, 120, dev=True), *_sides("m", "Space outside", -200, 300, skip="b"), *PADDING),
        *_group("Background", _colour("bg", "Background colour")), *_group("Border", *BORDER), *HIDE],
    "picture": [*_group("Size", *_PICTURE["size"], *_PICTURE["aspect"], *_PICTURE["fit"], *_PICTURE["place"]), *_PICTURE["bg"],
                *_group("Spacing", *MARGIN, *PADDING), *_PICTURE["rest"]],
    # a picture that is the background of its box
    "backdrop": [*_group("Size", *_PICTURE["size"], *_PICTURE["fit"]), *_PICTURE["bg"], *_group("Spacing", *MARGIN), *_PICTURE["rest"]],
    "icon": [*_group("Icon", _num("size", "Size", 12, 200, dev=True), _colour("colour", "Colour")),
             *_group("Background", _colour("bg", "Background colour"), _num("pad", "Space around the icon", 0, 60, dev=True), _num("radius", "Rounded corners", 0, 200)),
             *_group("Spacing", *MARGIN), *HIDE],
    "button": _button(_ROW_ALIGN),
    "button_in_row": _button(),   # its position is the position of the row
    "row": _group("Layout", _ROW_ALIGN, _num("gap", "Space between", 0, 100, dev=True)),
    "badge": [*_group("Text style", _colour("colour", "Text colour"), _colour("bg", "Background"), _num("size", "Size", 8, 40, dev=True),
                      _pick("weight", "Weight", WEIGHTS), CASE), *_group("Border", *BORDER), *HIDE],
    "card": [
        *_group("Background", _colour("bg", "Background colour"), *GRADIENT, {"name": "bg_image", "label": "Background picture", "type": "image", "dev": False}, *BG_PICTURE),
        *_group("Size", _num("width", "Width", 10, 100, "%", dev=True), _num("height", "Height", 20, 1200, dev=True), _num("min_height", "Minimum height", 0, 1200, dev=True),
                _pick("align", "Alignment of the content", ALIGN, dev=True)),
        *_group("Spacing", _num("pad", "Space inside, all sides", 0, 80, dev=True), *PADDING, *MARGIN),
        *_group("Border", *BORDER),
        *_group("Effects", SHADOW, OPACITY, _pick("hover", "Mouse over", [("none", "No effect"), ("lift", "Lift"), ("shadow", "Shadow")])), *HIDE],
    # --- header and footer ---
    "line": _type(),
    "link": _type(_colour("hover_colour", "Colour on mouse over")),
    "menu_link": _type(_colour("hover_colour", "Colour on mouse over"), _colour("current_colour", "Colour on the page it opens")),
    "tool": _tool(*_group("Label", FONT, _num("label_size", "Text size", 8, 40, dev=True), _pick("weight", "Text weight", WEIGHTS), CASE,
                          _num("gap", "Space between icon and text", 0, 40, dev=True))),
    "glyph": _tool(*_group("Background", _colour("bg", "Background colour"), {"name": "radius", "label": "Rounded corners", "type": "range", "min": 0, "max": 60, "step": 1, "unit": "px", "dev": False})),
    "bar": [*_BAR_BACKGROUND,
            *_group("Size", _num("height", "Height", 20, 900, dev=True), _num("width", "Width", 20, 100, "%", dev=True),
                    _pick("arrange", "Arrangement", [("space-between", "Spread out to the edges"), ("space-evenly", "Spread out evenly"), ("flex-start", "Left"),
                                                     ("center", "Centre"), ("flex-end", "Right")], dev=True)),
            *_group("Spacing", *PADDING, *MARGIN), *_LINES, *_group("Effects", SHADOW), *HIDE],
    "menu_bar": [*_BAR_BACKGROUND, *_group("Size", _num("row_height", "Height (computers and tablets)", 40, 110), _num("width", "Width", 40, 100, "%", dev=True)),
                 *_LINES, *_group("Effects", SHADOW)],
    "part": [*_group("Background", *GRADIENT, *BG_PICTURE),
             *_group("Spacing", _num("pad_top", "Space inside: top", 0, 200, dev=True, sides="Space inside"), _num("pad_right", "Space inside: right", 0, 200, dev=True, sides="Space inside"),
                     _num("pad_bottom", "Space inside: bottom", 0, 200, dev=True, sides="Space inside"), _num("pad_left", "Space inside: left", 0, 200, dev=True, sides="Space inside")),
             *_LINES, *_group("Effects", SHADOW), *HIDE],
    "grid": _group("Layout", _num("columns", "Columns", 1, 10, "", dev=True), _num("gap", "Space between", 0, 100, dev=True),
                   _num("row_gap", "Space between the rows", 0, 160, dev=True)),
    "strip": _group("Layout", _num("gap", "Space between", 0, 100, dev=True)),
    "overlay": _group("Overlay", _colour("overlay", "Overlay colour"), _num("overlay_opacity", "Overlay strength", 0, 100, "%")),
    "columns": _group("Layout",
        _pick("layout", "Arrangement", [("row", "Side by side"), ("reverse", "Side by side, swapped"),
                                        ("column", "Under each other"), ("column-reverse", "Under each other, swapped")], dev=True),
        _num("gap", "Space between", 0, 160, dev=True),
        _pick("valign", "Vertical position", [("flex-start", "Top"), ("center", "Middle"), ("flex-end", "Bottom")], dev=True)),
    "section": [
        *_group("Background", *GRADIENT, *BG_PICTURE, _colour("overlay", "Background overlay colour"), _num("overlay_opacity", "Overlay strength", 0, 100, "%")),
        *_group("Size", _num("section_width", "Section width (at most)", 320, 2400), _num("content_width", "Content width (at most)", 280, 2000),
                _num("height", "Height", 60, 1600, dev=True), _num("min_height", "Minimum height", 0, 1600, dev=True),
                _num("max_height", "Maximum height", 60, 3000, dev=True, help="Anything longer is cut off."),
                _pick("align", "Alignment of all texts and buttons", ALIGN, dev=True)),
        *_group("Spacing", _num("pad_top", "Space inside: top", 0, 300, dev=True, sides="Space inside"), _num("pad_right", "Space inside: right", 0, 300, dev=True, sides="Space inside"),
                _num("pad_bottom", "Space inside: bottom", 0, 300, dev=True, sides="Space inside"), _num("pad_left", "Space inside: left", 0, 300, dev=True, sides="Space inside"),
                _num("margin_top", "Space above the section", 0, 300, dev=True), _num("margin_bottom", "Space below the section", 0, 300, dev=True)),
        *_group("Border", *BORDER),
        *_group("Effects", SHADOW, OPACITY, _pick("animation", "Animation when it comes into view", [
            ("none", "No animation"), ("fade", "Fade in"), ("up", "Slide up"), ("left", "Slide in from the left"),
            ("right", "Slide in from the right"), ("zoom", "Zoom in")], help="“Original” keeps the website's own animation.")),
        *HIDE],
}


# --------------------------------------------------------------------------
# Content fields and elements
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Field:
    store: str            # "home:…", "section:…", "extras:…"; for items "row:…" or "extras:…"
    label: str
    type: str = "text"    # text, textarea, url, bool, select, number, colour, image, icon, slug, classes, css, product
    required: bool = False
    max: int = 0          # longest text; 0 = the database field's own limit
    choices: tuple = ()
    help: str = ""
    min: int = 0
    default: object = None

    @property
    def place(self):
        return self.store.split(":")[0]

    @property
    def name(self):
        return self.store.split(":")[1]


@dataclass(frozen=True)
class Element:
    key: str
    label: str
    style: str = ""        # a kind of STYLE; "" = content only
    selector: str = ""     # inside the section; for items: inside the card
    fields: tuple = ()
    inline: bool = False   # an inline element of the original markup: needs display:block before it can be aligned
    background: bool = False   # the picture is a CSS background, not an <img>
    group: str = ""        # selector of the box that positions a button
    display: str = ""      # what the original markup uses for `columns`
    help: str = ""
    each: tuple = ()       # (label, selector with {n}, how many): paragraphs or bullet points that also have a design of their own


@dataclass(frozen=True)
class Items:
    source: str            # cards, faqs, gallery, products, json, shapes, categories, reviews
    label: str             # "Cards"
    singular: str
    card: str              # selector of one item
    fields: tuple = ()
    elements: tuple = ()   # design of each item; also offered for all items together
    grid: str = ""
    grid_style: str = "grid"
    limit: int = 40
    help: str = ""
    order: tuple = ()      # elements whose order inside a card can be changed ({% part %} in the template)
    where: str = ""        # for links: NavLink.location
    prefix: str = ""       # in front of the row's id in an item's key, where several lists are in one document


@dataclass(frozen=True)
class Kind:
    label: str
    icon: str
    elements: tuple = ()
    items: Items = None
    main: str = ""              # the box that has the section's height
    top: str = ""               # the boxes with the space inside; "" = the section itself
    bottom: str = ""
    sides: str = ""
    clear: str = ""             # inner boxes with a background of their own, see-through when the section has one
    base: str = "transparent"   # background of the original section
    settings: tuple = ()        # more fields of the “Section” panel
    description: str = ""
    order: tuple = ()           # elements whose order can be changed ({% part %} in the template)
    lists: tuple = ()           # ((name, Items), …): several lists, instead of `items`
    blocks: Items = None        # added elements; None = BLOCKS
    section_fields: tuple = ()  # instead of SECTION_FIELDS
    section_style: str = "section"


def words(store, label, selector="", key="", required=False, long=False, inline=False, style="text", help="", each=()):
    return Element(key or store.split(":")[1].split("_")[-1], label, style, selector,
                   (Field(store, "Text", "textarea" if long else "text", required=required, help=help),), inline=inline, each=each)


def paragraphs(selector, label="Paragraph", most=8, position=":nth-of-type({n})"):
    return (label, selector + position, most)


def button(key, label, text, url, selector, group="", required=False, icon="", style="button"):
    return Element(key, label, style, selector, (
        Field(text, "Button text", required=required, help="" if required else "Empty = no button."),
        Field(url, "Opens", "url"),
        Field(f"extras:{key}_new_tab", "Open in a new tab", "bool"),
        Field(f"extras:{key}_icon", "Icon", "icon", default=icon)), group=group)


def picture(store, label, selector, key="image", background=False, required=False):
    return Element(key, label, "backdrop" if background else "picture", selector, (
        Field(store, "Picture", "image", required=required),
        Field(f"extras:{key}_mobile", "Other picture on phones", "image", help="Optional. Shown on phones instead of the picture above."),
        Field(f"extras:{key}_alt", "Description (alt text)", max=200, help="For search engines and people who can't see the picture.")),
        background=background)


ITEM_BUTTON = (
    Field("row:button_text", "Button text", max=60, help="Empty = no button."), Field("row:url", "Opens", "url", max=200),
    Field("extras:new_tab", "Open in a new tab", "bool"), Field("extras:button_icon", "Button icon", "icon"))
ITEM_PICTURE = (
    Field("row:image", "Picture", "image"), Field("extras:image_mobile", "Other picture on phones", "image"),
    Field("extras:alt", "Description (alt text)", max=200))
ACTIVE = Field("row:is_active", "Shown", "bool", default=True)
ITEM_ICON = (
    Field("extras:icon_type", "Icon or picture", "select", choices=(("", "Icon"), ("image", "My own picture"), ("none", "None"))),
    Field("row:icon", "Icon", "icon", max=60), Field("row:image", "Own picture", "image", help="Used with “My own picture”."))

CARD_OPTIONS = tuple(Field(f"section:{name}", label, "bool", default=True) for name, label in (
    ("show_title", "Product title"), ("show_price", "Price"), ("show_wishlist", "Wishlist heart"),
    ("show_swatches", "Metal colour selector"), ("show_thumbs", "Gallery thumbnails"),
    ("show_extra_images", "All photos of the colour (off: the first four)"), ("show_badge", "Badge (Sale / New)"),
    ("hover_effect", "Photo enlarges on mouse over")))
COLUMNS = (
    Field("section:columns_desktop", "Columns on computers", "select", choices=(("", "Original"), *((str(n), str(n)) for n in range(1, 7)))),
    Field("section:columns_tablet", "Columns on tablets", "select", choices=(("", "Original"), *((str(n), str(n)) for n in range(1, 5)))),
    Field("section:columns_mobile", "Columns on phones", "select", choices=(("", "Original"), ("1", "1"), ("2", "2"))))


def product_items(card, photo, title, price, note, own_text=True):
    return Items("products", "Products", "product", card, (
        Field("row:product", "Product", "product", required=True), ACTIVE,
        Field("row:image", "Own photo for this card", "image", help="Empty = the product's photo."),
        *([Field("row:text", "Own text", max=300, help="Empty = the product's short description.")] if own_text else []),
        Field("row:swatch_colours", "Colour dots", max=200, help="Metal colours in order, separated by commas. Empty = the product's colours.")),
        elements=(Element("card", "Card", "card"), Element("photo", "Photo", "picture", photo),
                  Element("title", "Product title", "text", title), Element("price", "Price", "text", price, inline=price.endswith("span")),
                  Element("note", "Note below the price", "text", note, inline=note.endswith("span")), Element("badge", "Badge (Sale / New)", "badge", ".card-badge"),
                  Element("quick", "“Quick add” button", "button", ".card-quick button")),
        limit=48, help="Names, prices and photos come from your products, so they are always up to date.")


def row_settings(prefix):
    return (Field(f"home:{prefix}_limit", "Number of products shown", "number", min=1, max=24),
            Field(f"home:{prefix}_category", "Category", "category",
                  help="Used only while no products are chosen: products of this category instead of the ticked ones."))


CUSTOM_TEXTS = (
    words("section:eyebrow", "Small text", ".cs-eyebrow, .cb-eyebrow"), words("section:heading", "Heading", ".cs-heading"),
    words("section:text", "Text", ".cs-text", long=True, help="Leave a blank line between paragraphs.", each=paragraphs(".cs-text")),
    button("button", "Button", "section:button_text", "section:button_url", ".cs-button", ".cs-actions"))
BANNER_TEXTS = (*CUSTOM_TEXTS[:3], button("button", "Button", "section:button_text", "section:button_url", ".cta"))
REVIEW_SETTINGS = (
    Field("extras:limit", "Number of reviews shown", "number", min=1, max=12, default=3),
    Field("extras:min_rating", "Only reviews with at least", "select", default="",
          choices=(("", "Any rating"), ("5", "5 stars"), ("4", "4 stars"), ("3", "3 stars"))))
REVIEW_ITEMS = Items("reviews", "Chosen reviews", "review", ".ht-card", (Field("row:review", "Review", "review", required=True),),
                     elements=(Element("card", "Card", "card"), Element("stars", "Stars", "text", ".ht-stars"),
                               Element("title", "Title", "text", "h3"), Element("text", "Review", "text", "blockquote"),
                               Element("name", "Name", "text", "figcaption")), grid=".ht-grid", limit=12,
                     help="Only approved reviews can be chosen, and their words can't be changed here. Nothing chosen = the newest ones.")
QUESTION = (Field("row:question", "Question", required=True, max=200), Field("row:answer", "Answer", "textarea", required=True))

BLOCK_FIELDS = (
    Field("row:type", "Kind of element", "select", required=True, default="text", choices=(
        ("heading", "Heading"), ("text", "Text"), ("image", "Picture"), ("button", "Button"), ("line", "Dividing line"))),
    Field("row:title", "Text", max=200), Field("row:text", "Text", "textarea", help="Leave a blank line between paragraphs."),
    *ITEM_PICTURE, *ITEM_BUTTON, ACTIVE)
BLOCK_ELEMENTS = (Element("card", "Box around it", "card"), Element("title", "Heading", "text", "h2"), Element("text", "Text", "text", ".cs-card-text"),
                  Element("image", "Picture", "picture", "img"), Element("button", "Button", "button", ".cs-card-button"))
# Elements that can be added above or below the content of any section.
BLOCKS = Items("json", "Added elements", "element", ".hs-block", (
    *BLOCK_FIELDS, Field("extras:place", "Place", "select", choices=(("", "Below the section's content"), ("above", "Above the section's content")))),
    elements=BLOCK_ELEMENTS)

PART_FIELDS = (
    Field("section:background_colour", "Background colour", "colour"), Field("section:background_image", "Background picture", "image"),
    Field("section:text_colour", "Text colour", "colour", help="For all texts and links, unless they have a colour of their own."))
HEADER_BLOCKS = Items("json", "Added elements", "element", ".hs-block", BLOCK_FIELDS, elements=BLOCK_ELEMENTS, limit=10, help="Shown above the top bar.")
CONTACT_HELP = "Used everywhere on the website, also under Site settings."


def links(name, label, where, card, style="link", selector="> a", singular="link"):
    return (name, Items("links", label, singular, card, (
        Field("row:label", "Text", required=True, max=60, default="New link"), Field("row:url", "Opens", "url", required=True, max=200, default="/shop/"),
        Field("row:open_in_new_tab", "Open in a new tab", "bool"), ACTIVE),
        elements=(Element("link", "Link", style, selector),), limit=30, where=where, prefix="link-"))


def tool(key, label, icon, selector, *fields, style="tool"):
    return Element(key, label, style, selector, (*fields, Field(f"extras:{key}_icon", "Icon", "icon", default=icon)))


KINDS = {
    "hero": Kind("Hero banner", "fa-panorama", (
        words("home:hero_eyebrow", "Small text", ".hero-content > p"),
        words("home:hero_heading", "Heading, first line", ".hero-content > h1", required=True,
              help="A small word at the end (in, of, the …) is shown at the start of the second line."),
        words("home:hero_heading_italic", "Heading, second line", ".hero-content > h2", key="heading2"),
        words("home:hero_text", "Description", ".hero-content > span", long=True, inline=True),
        picture("home:hero_image", "Picture", ".hero-image", background=True),
        Element("overlay", "Picture overlay", "overlay", ".hero-image"),
        button("button1", "First button", "home:hero_button1_text", "home:hero_button1_url",
               ".hero-content-box > button:not(.button2)", style="button_in_row"),
        button("button2", "Second button", "home:hero_button2_text", "home:hero_button2_url",
               ".hero-content-box > .button2", style="button_in_row", icon="fa-regular fa-calendar-days"),
        Element("buttons", "Button row", "row", ".hero-content-box"), Element("content", "Text box", "card", ".hero-content"),
        Element("layout", "Arrangement", "columns", ".hero-section")),
        main=".hero-section", top=".hero-content", bottom=".hero-content", sides=".hero-section", clear=".hero-section", base="var(--cream)",
        order=("eyebrow", "heading", "heading2", "text", "buttons"), description="Large picture with a heading and two buttons."),
    "features": Kind("Feature strip (icons)", "fa-icons", items=Items(
        "cards", "Features", "feature", ".feature-box", (
            Field("row:title", "Heading", required=True, max=120), Field("row:text", "Description", "textarea", help="Shown when “Show descriptions” is on."),
            *ITEM_ICON, Field("row:url", "Opens (optional)", "url", max=200), ACTIVE),
        elements=(Element("card", "Box", "card"), Element("icon", "Icon", "icon", ".benefit-icon, > i, .feature-icon"),
                  Element("title", "Heading", "text", "> p"), Element("text", "Description", "text", ".feature-text")),
        order=("icon", "title", "text"), grid=".features"), settings=(Field("extras:show_text", "Show descriptions", "bool"),),
        main=".features", top=".features", bottom=".features", sides=".features", description="A row of icons with short texts."),
    "begin": Kind("Three ways to begin", "fa-signs-post", (
        words("home:begin_eyebrow", "Small text", ".blogs > p"), words("home:begin_title", "Heading", ".blogs > h2", key="heading", required=True)),
        Items("cards", "Cards", "card", ".box1", (
            *ITEM_PICTURE, Field("row:title", "Heading", required=True, max=120), Field("row:text", "Description", "textarea"), *ITEM_BUTTON, ACTIVE),
            elements=(Element("card", "Card", "card"), Element("image", "Picture", "picture", "img.image-box"), Element("title", "Heading", "text", "> h1"),
                      Element("text", "Description", "text", "> span"), Element("button", "Button", "button", "> button")),
            order=("image", "title", "text", "button"), grid=".blogs-box"),
        main=".blogs-box", top=".blogs", bottom=".blogs-box", sides=".blogs-box", clear=".blogs, .blogs-box", base="var(--cream)",
        order=("eyebrow", "heading"), description="Cards with a picture, text and button."),
    "make": Kind("What we make", "fa-hands", (
        words("home:make_title", "Heading", ".made > h2", key="heading", required=True), words("home:make_subtitle", "Text", ".made > p", key="text")),
        Items("cards", "Cards", "card", ".made-box2", (
            *ITEM_PICTURE, Field("row:title", "Heading", required=True, max=120), Field("row:text", "Description", "textarea"),
            Field("row:url", "Opens", "url", max=200), Field("extras:new_tab", "Open in a new tab", "bool"), ACTIVE),
            elements=(Element("card", "Card", "card"), Element("image", "Picture", "picture", "img.image-box2"),
                      Element("title", "Heading", "text", "> h1"), Element("text", "Description", "text", "> span")), order=("image", "title", "text"), grid=".made-box"),
        main=".made-box", top=".made", bottom=".made-box", sides=".made-box", clear=".made, .made-box", base="var(--cream)",
        order=("heading", "text"), description="Smaller cards that open a page."),
    "styles": Kind("Ring styles grid", "fa-ring", (
        words("home:styles_title", "Heading", ".grid-p > h1", key="heading", required=True), words("home:styles_subtitle", "Text", ".grid-p > p", key="text")),
        Items("cards", "Ring styles", "style", ".ring", (
            *ITEM_PICTURE, Field("row:title", "Name", required=True, max=120), Field("row:text", "Description", "textarea", help="Shown when “Show descriptions” is on."),
            Field("row:url", "Opens", "url", max=200), Field("extras:new_tab", "Open in a new tab", "bool"), ACTIVE),
            elements=(Element("card", "Box", "card"), Element("image", "Picture", "picture", "img.ring-image"),
                      Element("title", "Name", "text", "> p"), Element("text", "Description", "text", ".ring-text")), order=("image", "title", "text"), grid=".GRID"),
        settings=(Field("extras:show_text", "Show descriptions", "bool"),),
        main=".GRID", top=".grid-p > h1", bottom=".GRID", sides=".GRID", clear=".grid-p > h1, .grid-p > p, .ring-grid, .ring > p", base="#FFFFFF",
        order=("heading", "text"), description="Grid of ring pictures with a name."),
    "shapes": Kind("Diamond shapes strip", "fa-diamond", (
        words("home:shapes_title", "Heading", ".shapeh1 > h1", key="heading", required=True),),
        Items("shapes", "Shapes", "shape", ".shape-box", (
            Field("row:image", "Picture", "image", help="Empty = the picture of the diamond shape."),
            Field("row:title", "Name", max=60, help="Empty = the name of the diamond shape."),
            Field("row:text", "Description", max=200), Field("row:url", "Opens", "url", max=200, help="Empty = the shop, filtered by this shape."), ACTIVE),
            elements=(Element("card", "Box", "card"), Element("image", "Picture", "picture", "img.shape-image"),
                      Element("title", "Name", "text", "> p"), Element("text", "Description", "text", ".shape-text")),
            order=("image", "title", "text"), grid=".shape", grid_style="strip",
            help="Changes here are for this strip only. The shop filter and your products keep the shapes of Catalogue › Diamond shapes."),
        main=".shape", top=".shapeh1", bottom=".shape", sides=".shape", clear=".shapeh1, .shape", base="var(--navy)",
        description="Your diamond shapes in one line."),
    "favourites": Kind("Engagement favourites", "fa-heart", (
        words("home:favourites_eyebrow", "Small text", ".short-content > p"),
        words("home:favourites_title", "Heading", ".short-content > h1", key="heading", required=True),
        words("home:favourites_text", "Text", ".short-content > span", inline=True),
        button("button", "Button", "home:favourites_button_text", "home:favourites_button_url", ".short-button > button", ".short-button")),
        product_items(".product", "img.main-image", ".content p", ".text > span", ".text > p"), settings=(*row_settings("favourites"), *COLUMNS, *CARD_OPTIONS),
        main=".conatiner", top=".short-note", bottom=".conatiner", sides=".conatiner", order=("eyebrow", "heading", "text"), description="A row of your products."),
    "workshop": Kind("Workshop section", "fa-hammer", (
        words("home:workshop_eyebrow", "Small text", ".A-content > span", inline=True),
        words("home:workshop_title", "Heading", ".A-content > h1", key="heading", required=True),
        words("home:workshop_text", "Text", ".A-content > p", long=True),
        words("home:workshop_points", "Bullet points", ".A-content li", long=True, help="One bullet point per line.", each=paragraphs(".A-content li", "Bullet point", 12)),
        picture("home:workshop_image", "Picture", "img.a-image"),
        button("button", "Button", "home:workshop_button_text", "home:workshop_button_url", ".A-content > button"),
        words("home:workshop_footnote_title", "Note, title", ".A-content > pre", key="note_title"),
        words("home:workshop_footnote", "Note", ".A-content > pre2", key="note", inline=True),
        Element("layout", "Arrangement", "columns", ".appointment")),
        main=".appointment", top=".appointment", bottom=".appointment", sides=".appointment", clear=".appointment", base="var(--cream)",
        order=("eyebrow", "heading", "text", "points", "button", "note_title", "note"), description="Picture beside a text with bullet points."),
    "new": Kind("New this season", "fa-wand-magic-sparkles", (
        words("home:new_eyebrow", "Small text", ".product-content > span", inline=True),
        words("home:new_title", "Heading", ".product-content > h1", key="heading", required=True), words("home:new_text", "Text", ".product-content > p"),
        button("button", "Button", "home:new_button_text", "home:new_button_url", ".product-content > button"),
        Element("layout", "Arrangement", "columns", ".product-grid")),
        product_items(".product-gallery", "img.main-image2", ".content2 p", ".text2 > p", ".text2 > span"), settings=(*row_settings("new"), *COLUMNS, *CARD_OPTIONS),
        main=".product-grid", top=".product-grid", bottom=".product-grid", sides=".product-grid", clear=".product-grid", base="#F6F5F1",
        order=("eyebrow", "heading", "text", "button"), description="Text beside a row of products."),
    "promo": Kind("Promotional banners", "fa-rectangle-ad", items=Items(
        "cards", "Banners", "banner", ".bg-section > div", (
            *ITEM_PICTURE, Field("row:title", "Heading", required=True, max=120), Field("row:text", "Text", "textarea"), *ITEM_BUTTON, ACTIVE),
        elements=(Element("card", "Banner", "card"), Element("image", "Picture", "picture", "img.image3"), Element("title", "Heading", "text", "> h1"),
                  Element("text", "Text", "text", "> p"), Element("button", "Button", "button", "> button")), order=("image", "title", "text", "button"), grid=".bg-section"),
        main=".bg-section", top=".bg-section", bottom=".bg-section", sides=".bg-section", description="Two or more banners beside each other."),
    "visit": Kind("Plan your visit banner", "fa-calendar-check", (
        words("home:visit_eyebrow", "Small text", ".banner > span"), words("home:visit_title", "Heading", ".banner > h1", key="heading", required=True),
        words("home:visit_text", "Text", ".banner > p"),
        button("button", "Button", "home:visit_button_text", "home:visit_button_url", ".banner > button", icon="fa-regular fa-calendar-days")),
        main=".banner", top=".banner", bottom=".banner", sides=".banner", clear=".banner", base="var(--navy-dark)",
        order=("eyebrow", "heading", "text", "button"), description="Banner over the full width. Its picture is the background picture under “Section”."),
    "making": Kind("The making path", "fa-list-check", (
        words("home:making_title", "Heading", ".accordion-content > h1", key="heading", required=True),
        words("home:making_text", "Text", ".accordion-content > p", long=True),
        button("button", "Button", "home:making_button_text", "home:making_button_url", ".accordion-content > button"),
        Element("layout", "Arrangement", "columns", ".accordion-box")),
        Items("cards", "Steps", "step", "#accordion > li", (
            Field("row:title", "Heading", required=True, max=120), Field("row:text", "Description", "textarea"),
            Field("extras:icon_type", "Icon or picture", "select", choices=(("", "None"), ("icon", "Icon"), ("image", "My own picture"))),
            *ITEM_ICON[1:], ACTIVE),
            elements=(Element("card", "Step", "card"), Element("icon", "Icon or picture", "icon", ".step-icon"),
                      Element("title", "Heading", "text", "> label"), Element("text", "Description", "text", ".content p"))),
        main=".accordion-box", top=".accordion-box", bottom=".accordion-box", sides=".accordion-box", clear=".accordion-box", base="var(--cream)",
        order=("heading", "text", "button"), description="Text beside steps that open."),
    "about": Kind("About / London jewellery house", "fa-landmark", (
        words("home:about_title", "Heading", ".content00 > h1", key="heading", required=True),
        words("home:about_text", "Text", ".content00 > p", long=True, help="Leave a blank line between paragraphs.", each=paragraphs(".content00 > p")),
        picture("home:about_image", "Picture", ".image00 img"),
        button("button", "Button", "home:about_button_text", "home:about_button_url", ".content00 > button"),
        Element("layout", "Arrangement", "columns", ".last-image")),
        main=".last-image", top=".last-image", bottom=".last-image", sides=".last-image", order=("heading", "text", "button"), description="Picture beside a longer text."),
    "faq": Kind("FAQ section", "fa-circle-question", (
        words("home:faq_title", "Heading", ".last-section2", key="heading", required=True),
        Element("heading_box", "Heading bar", "card", ".last-section2"), Element("group", "Group names", "text", ".last-section > ul > h1", each=("Group name", ".last-section > ul:nth-of-type({n}) > h1", 6))),
        Items("faqs", "Questions", "question", ".last-section > ul > li", (
            *QUESTION, Field("row:group", "Group", "select", required=True, choices=tuple(FAQ.Group.choices), default="orders"), ACTIVE),
            elements=(Element("card", "Box", "card"), Element("title", "Question", "text", "> label"), Element("text", "Answer", "text", ".content1 p")),
            limit=100, help="The same questions are on your FAQ page (/faqs/)."),
        main=".last-section", top=".last-section", bottom=".last-section", sides=".last-section", description="Questions that open, in groups."),
    "categories": Kind("Product categories", "fa-layer-group", (
        words("section:heading", "Heading", ".made > h2", help="Empty = “Shop by category”."), words("section:text", "Text", ".made > p", long=True)),
        Items("categories", "Categories", "category", ".made-box2", (
            Field("row:category", "Category", "category", required=True),
            Field("row:image", "Own picture", "image", help="Empty = the picture of the category."), Field("row:title", "Own name", max=80, help="Empty = the name of the category."),
            Field("row:text", "Own description", max=200, help="Empty = the category's description."), Field("row:url", "Opens", "url", max=200, help="Empty = the category's page."), ACTIVE),
            elements=(Element("card", "Card", "card"), Element("image", "Picture", "picture", ".image-box2"),
                      Element("title", "Name", "text", "> h1"), Element("text", "Description", "text", "> span")), order=("image", "title", "text"), grid=".made-box", limit=24,
            help="Nothing chosen = your first six main categories. The categories themselves are not changed."),
        main=".made-box", top=".made", bottom=".made-box", sides=".made-box", clear=".made, .made-box", base="var(--cream)",
        order=("heading", "text"), description="Links to your categories."),
    "testimonials": Kind("Testimonials", "fa-star-half-stroke", (
        words("section:eyebrow", "Small text", ".ht-eyebrow", help="Empty = “Kind words”."), words("section:heading", "Heading", "h2", help="Empty = “What our clients say”.")),
        REVIEW_ITEMS, settings=REVIEW_SETTINGS, main=".home-testimonials", top=".home-testimonials", bottom=".home-testimonials", sides=".home-testimonials",
        order=("eyebrow", "heading"), description="Approved customer reviews."),
    # ----- sections you add -----
    "custom_hero": Kind("Hero banner", "fa-panorama", (
        words("section:eyebrow", "Small text", ".hero-content > p"), words("section:heading", "Heading, first line", ".hero-content > h1"),
        Element("heading2", "Heading, second line", "text", ".hero-content > h2", (Field("extras:heading2", "Text", max=100),)),
        words("section:text", "Description", ".hero-content > span", long=True, inline=True),
        picture("section:image", "Picture", ".hero-image", background=True), Element("overlay", "Picture overlay", "overlay", ".hero-image"),
        button("button1", "First button", "section:button_text", "section:button_url", ".hero-content-box > button:not(.button2)", style="button_in_row"),
        Element("button2", "Second button", "button_in_row", ".hero-content-box > .button2", (
            Field("extras:button2_text", "Button text", max=60, help="Empty = no button."), Field("extras:button2_url", "Opens", "url", max=200),
            Field("extras:button2_new_tab", "Open in a new tab", "bool"), Field("extras:button2_icon", "Icon", "icon"))),
        Element("buttons", "Button row", "row", ".hero-content-box"), Element("content", "Text box", "card", ".hero-content"), Element("layout", "Arrangement", "columns", ".hero-section")),
        main=".hero-section", top=".hero-content", bottom=".hero-content", sides=".hero-section", clear=".hero-section", base="var(--cream)",
        order=("eyebrow", "heading", "heading2", "text", "buttons"), description="Large picture with a heading and two buttons."),
    "custom_image_text": Kind("Image and text", "fa-image", (
        *CUSTOM_TEXTS, picture("section:image", "Picture", ".cit-image img"), Element("layout", "Arrangement", "columns", ".custom-image-text", display="grid")),
        main=".custom-image-text", top=".custom-image-text", bottom=".custom-image-text", sides=".custom-image-text", order=("eyebrow", "heading", "text", "button"), description="A picture beside a text."),
    "custom_text": Kind("Text only", "fa-align-left", CUSTOM_TEXTS, main=".custom-text", top=".custom-text", bottom=".custom-text",
                        sides=".custom-text", order=("eyebrow", "heading", "text", "button"), description="Heading, paragraphs and a button."),
    "custom_gallery": Kind("Image gallery", "fa-images", CUSTOM_TEXTS, Items(
        "gallery", "Pictures", "picture", ".cg-grid figure", (
            Field("row:image", "Picture", "image", required=True), Field("row:alt_text", "Description (alt text)", max=200),
            Field("row:caption", "Caption", max=200), Field("row:link_url", "Opens", "url", max=200)),
        elements=(Element("image", "Picture", "picture", "img"), Element("caption", "Caption", "text", "figcaption")), order=("image", "caption"), grid=".cg-grid", limit=60),
        main=".custom-gallery", top=".custom-gallery", bottom=".custom-gallery", sides=".custom-gallery", order=("eyebrow", "heading", "text"), description="Pictures in a grid."),
    "custom_banner": Kind("Promotional banner", "fa-rectangle-ad", BANNER_TEXTS, main=".custom-banner", top=".custom-banner", bottom=".custom-banner",
                          sides=".custom-banner", clear=".custom-banner", base="var(--navy-dark)",
                          order=("eyebrow", "heading", "text", "button"), description="Coloured banner. Its picture is the background picture under “Section”."),
    "custom_products": Kind("Product collection", "fa-gem", (
        words("section:eyebrow", "Small text", ".hs-eyebrow"), words("section:heading", "Heading", ".hs-head h2"),
        words("section:text", "Text", ".hs-text", long=True, help="Leave a blank line between paragraphs.", each=paragraphs(".hs-text", position=":nth-child({n} of .hs-text)")), button("button", "Button", "section:button_text", "section:button_url", ".hs-button")),
        product_items(".hs-card", ".hs-photo img", ".hs-title a", ".hs-price", ".hs-note", own_text=False), settings=(
            Field("section:source", "Fill automatically with", "select", choices=tuple(HomeSection.Source.choices), default="manual",
                  help="Used only while no products are chosen."),
            Field("section:category", "Category", "category", help="For “Products of a category”. Includes its sub-categories."),
            Field("section:product_limit", "Number of products shown", "number", min=1, max=24, default=4),
            Field("section:layout", "Layout", "select", choices=tuple(HomeSection.Layout.choices), default="row"), *COLUMNS, *CARD_OPTIONS),
        main=".hs-products", top=".hs-products", bottom=".hs-products", sides=".hs-products", order=("eyebrow", "heading", "text"), description="Products you choose, or filled automatically."),
    "custom_cards": Kind("Feature cards", "fa-table-cells-large", CUSTOM_TEXTS, Items(
        "json", "Cards", "card", ".cs-card", (
            *ITEM_PICTURE, Field("row:title", "Heading", max=120), Field("row:text", "Description", "textarea"), *ITEM_BUTTON, ACTIVE),
        elements=(Element("card", "Card", "card"), Element("image", "Picture", "picture", ".cs-card-image"), Element("title", "Heading", "text", "h3"),
                  Element("text", "Description", "text", ".cs-card-text"), Element("button", "Button", "button", ".cs-card-button")), order=("image", "title", "text", "button"), grid=".cs-cards"),
        main=".custom-cards", top=".custom-cards", bottom=".custom-cards", sides=".custom-cards", order=("eyebrow", "heading", "text"), description="Cards with a picture, text and button."),
    "custom_icons": Kind("Icon grid", "fa-icons", CUSTOM_TEXTS, Items(
        "json", "Icons", "icon", ".cs-icon-box", (*ITEM_ICON, Field("row:title", "Heading", max=120), Field("row:text", "Description", "textarea"),
                                                   Field("row:url", "Opens (optional)", "url", max=200), ACTIVE),
        elements=(Element("card", "Box", "card"), Element("icon", "Icon", "icon", ".cs-icon"), Element("title", "Heading", "text", "h3"),
                  Element("text", "Description", "text", ".cs-card-text")), order=("icon", "title", "text"), grid=".cs-icons"),
        main=".custom-icons", top=".custom-icons", bottom=".custom-icons", sides=".custom-icons", order=("eyebrow", "heading", "text"), description="Icons with short texts."),
    "custom_testimonials": Kind("Testimonials", "fa-star-half-stroke", (
        words("section:eyebrow", "Small text", ".ht-eyebrow", help="Empty = “Kind words”."), words("section:heading", "Heading", "h2", help="Empty = “What our clients say”.")),
        REVIEW_ITEMS, settings=REVIEW_SETTINGS, main=".home-testimonials", top=".home-testimonials", bottom=".home-testimonials", sides=".home-testimonials",
        order=("eyebrow", "heading"), description="Approved customer reviews."),
    "custom_faq": Kind("Questions & answers", "fa-circle-question", CUSTOM_TEXTS, Items(
        "json", "Questions", "question", ".cs-question", (*QUESTION, ACTIVE),
        elements=(Element("card", "Box", "card"), Element("title", "Question", "text", "summary"), Element("text", "Answer", "text", ".cs-card-text"))),
        main=".custom-faq", top=".custom-faq", bottom=".custom-faq", sides=".custom-faq", order=("eyebrow", "heading", "text"), description="Questions for this section only."),
    "custom_content": Kind("Custom content", "fa-puzzle-piece", items=Items("json", "Elements", "element", ".cs-block", BLOCK_FIELDS, elements=BLOCK_ELEMENTS),
        main=".custom-content", top=".custom-content", bottom=".custom-content", sides=".custom-content",
        description="Any order of headings, texts, pictures and buttons."),
    # ----- header and footer of every page -----
    "site_header": Kind("Header", "fa-window-maximize", (
        Element("topbar", "Top bar", "bar", "> .navbar", help="Tablets and phones don't show this bar; its texts are in the menu there."),
        words("site:announcement_left", "Top bar: text on the left", "> .navbar > p:nth-of-type(1)", key="text_left", style="line"),
        words("site:announcement_center", "Top bar: text in the middle", "> .navbar > p:nth-of-type(2)", key="text_centre", style="line"),
        Element("phone", "Top bar: phone number", "line", "> .navbar > p:nth-of-type(3)", (Field("site:phone", "Phone number", required=True, help=CONTACT_HELP),)),
        Element("bar", "Logo bar", "bar", "> .nav-bar"),
        Element("button", "Button", "button_in_row", ".nav-bar > .book", (
            Field("site:header_button_text", "Button text", required=True), Field("extras:button_short", "Text on tablets and phones", max=12, default="Book"),
            Field("site:header_button_url", "Opens", "url", required=True),
            Field("extras:button_new_tab", "Open in a new tab", "bool"), Field("extras:button_icon", "Icon", "icon"))),
        Element("logo", "Logo", "picture", ".nav-bar > .logo img", (
            Field("site:logo", "Logo", "image"), Field("extras:logo_alt", "Description (alt text)", max=200, help="Empty = the name of the website."))),
        Element("icons", "Icons: spacing", "strip", ".nav-bar > .icon-box"),
        tool("search", "Search", "fa-solid fa-magnifying-glass", ".icon-box > .search > i", style="glyph"),
        tool("wish", "Wishlist", "fa-regular fa-heart", ".icon-box > .wish", Field("extras:wish_label", "Text", max=30, default="wishlist")),
        tool("account", "Account", "fa-regular fa-user", ".icon-box > .acount", Field("extras:account_label", "Text", max=30, default="Account")),
        tool("bag", "Bag", "fa-solid fa-basket-shopping", ".icon-box > .bag", Field("extras:bag_label", "Text", max=30, default="bag")),
        Element("count", "Number on the icons", "badge", ".icon-count, .row-bag > b", help="How many pieces are in the bag or on the wishlist. In this preview it is an example."),
        Element("search_box", "Search field", "button_in_row", ".header-search > button", (
            Field("extras:search_placeholder", "Text in the empty field", max=60, default="Search rings, diamonds…"),
            Field("extras:search_button", "Button text", max=20, default="Search")), help="The design is for its button."),
        Element("menu_button", "Menu button (tablets and phones)", "glyph", ".nav-bar > .menu-toggle"),
        Element("menu_row", "Menu row", "menu_bar", "> .nav-menu-box", help="This row stays at the top of the window while the page scrolls."),
        Element("menu_gap", "Menu links: spacing", "strip", ".nav-menu > ul"),
        Element("menu_links", "All menu links", "menu_link", ".nav-menu > ul > li > a", help="A link's own design wins over this one."),
        Element("row_logo", "Small logo in the menu row", "picture", ".row-logo img", (
            Field("extras:row_logo", "Other picture", "image", help="Empty = the logo. Shown after scrolling down."),)),
        Element("row_bag", "Bag in the menu row", "glyph", ".row-bag", help="Shown after scrolling down."),
        words("extras:account_menu", "Account link in the phone menu", ".nav-menu > ul > li.m-only > a", key="account_menu", style="line"),
        Element("menu_note", "Notes in the phone menu", "text", ".nav-menu .menu-note", help="The two texts of the top bar.")),
        lists=(links("menu", "Menu links", "header", ".nav-menu > ul > li", "menu_link", singular="menu link"),),
        order=("search", "wish", "account", "bag"), blocks=HEADER_BLOCKS, section_fields=PART_FIELDS, section_style="part"),
    "site_footer": Kind("Footer", "fa-window-minimize", (
        Element("main", "Link columns", "bar", ".pannel1"),
        Element("titles", "All column titles", "text", ":where(.pannel1 > ul) > p", help="A title's own design wins over this one."),
        Element("links", "All links of the columns", "link", ".pannel1 > ul > li > a", help="A link's own design wins over this one."),
        words("site:footer_col1_title", "Column 1: title", ".footer-col-1 > p", key="title1"), words("site:footer_col2_title", "Column 2: title", ".footer-col-2 > p", key="title2"),
        words("site:footer_col3_title", "Column 3: title", ".footer-col-3 > p", key="title3"),
        Element("column1", "Column 1", "card", ".footer-col-1"), Element("column2", "Column 2", "card", ".footer-col-2"), Element("column3", "Column 3", "card", ".footer-col-3"),
        Element("contact", "Contact box", "card", ".footer-contact"),
        words("site:footer_contact_title", "Contact box: title", ".footer-contact > ul > span", key="contact_title", inline=True),
        Element("hours", "Opening hours", "line", ".footer-contact li.at-hours > a", (Field("site:opening_hours", "Text", required=True, help=CONTACT_HELP),)),
        words("site:opening_hours_note", "Opening hours: note", ".footer-contact li.at-hours > pre", key="hours_note", style="line"),
        Element("address", "Address", "line", ".footer-contact li.at-address > a", (Field("site:address", "Text", required=True, help=CONTACT_HELP),)),
        Element("phone", "Phone number", "line", ".footer-contact li.at-phone > a", (Field("site:phone", "Text", required=True, help=CONTACT_HELP),)),
        Element("email", "Email address", "line", ".footer-contact li.at-email > a", (Field("site:email", "Text", "email", required=True, help=CONTACT_HELP),)),
        Element("contact_icons", "Contact icons", "glyph", ".footer-contact li > a > i"),
        Element("button", "Button", "button", ".footer-contact > button", (
            Field("site:footer_button_text", "Button text", required=True), Field("extras:button_url", "Opens", "url", max=200, default="/book-appointment/"),
            Field("extras:button_new_tab", "Open in a new tab", "bool"), Field("extras:button_icon", "Icon", "icon"))),
        words("site:footer_note", "Note", ".foot-p", key="note", long=True),
        Element("legal", "Bottom row", "bar", ".footer-legal"), Element("legal_gap", "Bottom row: spacing", "strip", ".footer-legal > ul"),
        words("site:copyright_text", "Copyright", ".footer-legal > ul > li.at-copyright > a", key="copyright", required=True, style="link"),
        Element("social", "Social media icons", "glyph", ".footer-social > a > i", tuple(
            Field(f"site:{name}_url", label, "web", help="Empty = no icon." if name == "facebook" else "") for name, label in (
                ("facebook", "Facebook"), ("instagram", "Instagram"), ("tiktok", "TikTok"), ("pinterest", "Pinterest"), ("youtube", "YouTube")))),
        Element("social_row", "Social media: row", "bar", ".footer-social"),
        words("site:credit_text", "Credit line", ".footer-price-p > p", key="credit", style="line"),
        Element("payments", "Payment icons: row", "bar", ".footer-price2"), Element("payments_gap", "Payment icons: spacing", "strip", ".footer-price2-image")),
        lists=(links("links1", "Links of column 1", "footer_1", ".footer-col-1 > li"), links("links2", "Links of column 2", "footer_2", ".footer-col-2 > li"),
               links("links3", "Links of column 3", "footer_3", ".footer-col-3 > li"),
               links("legal_links", "Links of the bottom row", "footer_bottom", ".footer-legal > ul > li", selector=""),
               ("payment_icons", Items("icons", "Payment icons", "icon", ".footer-price2-image > img", (
                   Field("row:image", "Picture", "image", help="Without a picture the icon isn't shown."), Field("row:name", "Name", required=True, max=60, default="Card"), ACTIVE),
                   elements=(Element("image", "Icon", "picture"),), limit=20, prefix="icon-"))),
        clear=".footer-main, .pannel1, .foot-p, .footer-price, .footer-price > ul, .footer-social, .footer-price-p, .footer-price2",
        order=("column1", "column2", "column3", "contact"), section_fields=PART_FIELDS, section_style="part"),
    # ----- the design of the whole homepage: not a section, stored in HomePage.design -----
    "global": Kind("Whole homepage", "fa-swatchbook", (
        Element("headings", "All headings", "text", "h1, h2", help="A section's own setting wins over these."),
        Element("paragraphs", "All texts", "text", "p, li, blockquote"),
        Element("buttons", "All buttons", "button", "button:not(.color):not([data-thumb]), .cta, .hs-button, .cs-button, .cs-card-button"))),
}
SECTION_FIELDS = (
    Field("section:admin_title", "Name in the dashboard", max=120),
    Field("section:anchor", "Address on the page", "slug", max=60, help="For links like /#workshop. Letters, numbers and dashes."),
    Field("section:background_colour", "Background colour", "colour"), Field("section:background_image", "Background picture", "image"),
    Field("section:text_colour", "Text colour", "colour", help="For all texts of the section."),
    Field("section:spacing", "Space above and below", "select", choices=(("", "Normal"), ("compact", "Compact"), ("spacious", "Spacious")),
          help="Quick choice. Exact values are under “Size and spacing”."),
)
ADVANCED_FIELDS = (
    Field("extras:css_class", "Extra CSS classes", "classes", max=120, help="Separated by spaces, for use in Custom CSS."),
    Field("extras:css", "CSS of this section", "css", max=20000,
          help="Works inside this section only. Example: h1 { letter-spacing: 2px; } — use & for the section itself."))
ADDABLE = ["custom_hero", "custom_image_text", "custom_text", "custom_gallery", "custom_banner", "custom_products", "custom_cards",
           "custom_icons", "custom_testimonials", "custom_faq", "custom_content"]


def collections(kind):
    """The lists of a document: the section's own items, and the elements added to it."""
    k = KINDS[kind]
    out = {"items": k.items} if k.items else dict(k.lists)
    if kind not in ("global", "custom_content"):  # there the items are such elements already
        out["blocks"] = k.blocks or BLOCKS
    return out


def elements_of(kind):
    """The section's elements, the single paragraphs of its texts, the columns of its items, and the design that
    automatically chosen items share ("items_<key>"; items chosen one by one have only their own, see documents.unshare)."""
    k = KINDS[kind]
    out = []
    for e in k.elements:
        out.append(e)
        if e.each:
            label, selector, most = e.each
            out += [Element(f"{e.key}_{n}", f"{label} {n}", e.style, selector.format(n=n), inline=e.inline) for n in range(1, most + 1)]
    if k.items:
        if k.items.grid:
            out.append(Element("grid", "Columns and spacing" if k.items.grid_style == "grid" else "Spacing", k.items.grid_style, k.items.grid))
        for e in k.items.elements:
            selector = ", ".join(f"{k.items.card} {part.strip()}".strip() for part in e.selector.split(","))
            out.append(Element(f"items_{e.key}", e.label, e.style, selector, inline=e.inline))
    return out


def content_fields(kind):
    """Every content field of the section, without its items."""
    if kind == "global":
        return []
    k = KINDS[kind]
    return [f for e in k.elements for f in e.fields] + list(k.settings) + list(k.section_fields or SECTION_FIELDS) + list(ADVANCED_FIELDS)


def db_field(field):
    model = {"home": HomePage, "section": HomeSection, "site": SiteSettings}.get(field.place)
    return model._meta.get_field(field.name) if model else None


def max_length(field):
    if field.max and field.type not in ("number",):
        return field.max
    stored = db_field(field)
    return getattr(stored, "max_length", None) or 5000


def _field_info(f):
    info = {"id": f.store, "label": f.label, "type": f.type, "required": f.required, "help": f.help}
    if f.choices:
        info["choices"] = [list(c) for c in f.choices]
    if f.type == "number":
        info.update(min=f.min, max=f.max)
    elif f.type in ("text", "textarea", "url", "slug", "classes", "css", "email", "web"):
        info["maxlength"] = max_length(f)
    if f.default is not None:
        info["default"] = f.default
    return info


def _element_info(e, fields=None, parent=""):
    return {"key": e.key, "label": e.label, "style": e.style, "selector": e.selector, "help": e.help, "parent": parent,
            "background": e.background, "fields": [_field_info(f) for f in (e.fields if fields is None else fields)]}


# Which element of an item a field belongs to (the first one that exists; everything else belongs to the card).
FIELD_OF = {"image": ("image", "photo", "icon"), "image_mobile": ("image",), "alt": ("image",), "alt_text": ("image",), "link_url": ("image",),
            "title": ("title",), "question": ("title",), "caption": ("caption",), "text": ("text", "note", "title"), "answer": ("text",),
            "button_text": ("button",), "url": ("button",), "new_tab": ("button",), "button_icon": ("button",),
            "icon": ("icon",), "icon_type": ("icon",)}


def _collection_info(spec):
    keys, fields = [e.key for e in spec.elements], {e.key: [] for e in spec.elements}
    for f in spec.fields:
        fields[next((k for k in FIELD_OF.get(f.name, ()) if k in keys), keys[0])].append(f)
    return {"source": spec.source, "label": spec.label, "singular": spec.singular, "card": spec.card, "limit": spec.limit, "help": spec.help,
            "free": spec.fields[0].name == "type", "elements": [_element_info(e, fields[e.key]) for e in spec.elements], "order": spec.order}


def for_editor(kind):
    """The definitions as plain data for the editor's JavaScript."""
    k, section = KINDS[kind], kind != "global"
    every = elements_of(kind)
    parents = {f"{e.key}_{n}": e.key for e in k.elements if e.each for n in range(1, e.each[2] + 1)}
    own = {e.key for e in k.elements} | set(parents)
    return {
        "kind": kind, "label": k.label, "style": STYLE, "icons": list(ICONS.items()), "lineIcons": list(LINE_ICONS.items()),
        "elements": [_element_info(e, parent=parents.get(e.key, "")) for e in every if e.key in own],
        "settings": [_field_info(f) for f in k.settings],
        "section": [_field_info(f) for f in k.section_fields or SECTION_FIELDS] if section else [], "sectionStyle": k.section_style,
        "advanced": [_field_info(f) for f in ADVANCED_FIELDS] if section else [],
        "grid": next((_element_info(e) for e in every if e.key == "grid"), None),
        "shared": [_element_info(e) for e in every if e.key.startswith("items_")],
        "order": k.order,
        "collections": {name: _collection_info(spec) for name, spec in collections(kind).items()},
    }


def section_element(kind):
    return Element("section", "Section", KINDS[kind].section_style)
