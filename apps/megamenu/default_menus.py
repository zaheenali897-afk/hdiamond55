"""The starting mega menus of the website: header links, the shop attributes they filter by, columns and items.

Loaded ONCE (migration 0002 for an existing website, `setup_site` for a new one). After that everything is edited in
Dashboard › Mega menu and this file is never applied again. It only adds what is missing: products are not touched,
existing categories, shapes and attribute values are reused.
"""
from django.utils.text import slugify

from .library import SHAPE_FILES

SHAPES = ["Round", "Cushion", "Pear", "Radiant", "Marquise", "Princess", "Emerald", "Oval", "Asscher", "Heart"]
GEM_SHAPES = ["Round", "Oval", "Princess", "Cushion", "Emerald", "Pear", "Radiant", "Asscher", "Marquise", "Heart"]
GEMSTONES = ["Sapphire", "Aquamarine", "Emerald", "Ruby", "Tanzanite", "Topaz", "Garnet", "Tourmaline", "Peridot", "Amethyst"]
DIAMOND_COLOURS = ["Red", "Orange", "Yellow", "Green", "Blue", "Purple", "Pink", "White", "Black", "Gray", "Dark Green"]
GEM_COLOURS = ["Red", "Orange", "Yellow", "Green", "Blue", "Purple", "Pink", "Brown", "Gray"]

# attribute slug: (name, values)
ATTRIBUTES = {
    "gemstone": ("Gemstone", GEMSTONES + ["Diamond"]),
    "stone-colour": ("Stone colour", DIAMOND_COLOURS + ["Brown"]),
    "diamond-type": ("Diamond type", ["Natural", "Lab-grown"]),
    "setting-style": ("Setting style", ["Solitaire", "Halo", "Hidden Halo", "Trilogy", "Side Stone", "Shaped", "Plain"]),
}
# slug: (name, slug of the parent)
CATEGORIES = {
    "engagement-rings": ("Engagement Rings", None), "wedding-rings": ("Wedding Rings", None),
    "diamonds": ("Diamonds", None), "gemstones": ("Gemstones", None),
    "earrings": ("Earrings", None), "pendants": ("Pendants", None),
    "womens-wedding-rings": ("Women's Wedding Rings", "wedding-rings"),
    "mens-unique-wedding-rings": ("Men's Unique Wedding Rings", "wedding-rings"),
    "mens-diamond-set-wedding-rings": ("Men's Diamond Set Wedding Rings", "wedding-rings"),
    "mens-plain-wedding-rings": ("Men's Plain Wedding Rings", "wedding-rings"),
    "stud-earrings": ("Stud Earrings", "earrings"), "hoop-and-drop-earrings": ("Hoop & Drop Earrings", "earrings"),
}
# label, address, other names the same link may already have
NAVIGATION = [
    ("Home", "/", ()), ("Engagement Rings", "/shop/category/engagement-rings/", ()),
    ("Wedding Rings", "/shop/category/wedding-rings/", ()), ("Jewellery", "/shop/", ("Jewelry",)),
    ("Diamonds", "/shop/category/diamonds/", ()), ("Gemstones", "/shop/category/gemstones/", ()),
    ("Gold for Exchange", "/page/gold-for-exchange/", ()), ("Our Workshop", "/#workshop", ("Workshop",)),
]
BESPOKE = "/book-appointment/?interest=Bespoke+design"


def cat(title, slug, page_title="", description="", **filters):
    return {"title": title, "category": slug, "page_title": page_title, "description": description, **filters}


def url(title, address, **extra):
    return {"title": title, "destination": "url", "custom_url": address, **extra}


def page(title, built_in, **extra):
    return {"title": title, "destination": "page", "built_in_page": built_in, **extra}


def shape_items(names, category, heading, **filters):
    # "Emerald-cut", so that the shape is never confused with emerald gemstones
    return [cat(n, category, heading.format("Emerald-cut" if n == "Emerald" and "{0}-cut" not in heading else n), shape=n, library_image=f"images/{SHAPE_FILES[n]}", **filters)
            for n in names]


def discover(category, word, name):
    return [cat("Best sellers", category, f"Best-selling {word}", label="best"),
            cat("Ready to ship", category, f"{name} ready to ship", label="ready"),
            page("Book appointment", "appointments:book"),
            url("Speak to a gemologist", "/contact/")]


def picture(group, name):
    return f"megamenu/{group}-{slugify(name)}.webp"


def menus():
    """{header label: [column, …]}"""
    women, rings = "womens-wedding-rings", "engagement-rings"
    return {
        "Wedding Rings": [
            {"heading": "Womens", "width": 33, "items": [
                cat("Black Diamond", women, "Women's black diamond wedding rings", gemstone="Diamond", colour="Black"),
                cat("Diamond", women, "Women's diamond wedding rings", gemstone="Diamond"),
                cat("Emerald", women, "Women's emerald wedding rings", gemstone="Emerald"),
                cat("Ruby", women, "Women's ruby wedding rings", gemstone="Ruby"),
                cat("Sapphire", women, "Women's sapphire wedding rings", gemstone="Sapphire"),
                cat("Shaped", women, "Women's shaped wedding rings", style="Shaped"),
                cat("Plain Wedding Ring", women, "Women's plain wedding rings", style="Plain")]},
            {"heading": "Mens", "width": 33, "items": [
                cat("Men's Unique Wedding Rings", "mens-unique-wedding-rings"),
                cat("Men's Diamond Set Wedding Rings", "mens-diamond-set-wedding-rings"),
                cat("Men's Plain Wedding Rings", "mens-plain-wedding-rings")]},
            {"heading": "Ready to ship", "width": 33, "items": [
                cat("Wedding Rings", "wedding-rings", "Wedding rings ready to ship", label="ready")]},
        ],
        "Engagement Rings": [
            {"heading": "Create your own", "width": 27, "items": [
                cat("Start with a diamond setting", rings, "Choose a setting for your diamond",
                    "Browse our engagement ring settings, then choose the diamond to go with it.", icon="ring"),
                cat("Start with a gemstone setting", rings, "Choose a setting for your gemstone",
                    "Browse our engagement ring settings, then talk to us about the gemstone you would like.", icon="ring-gem"),
                cat("Start with a diamond", "diamonds", icon="diamond"),
                cat("Start with a coloured diamond", "diamonds", "Coloured diamonds", label="coloured", icon="diamond-gold"),
                cat("Start with a gemstone", "gemstones", icon="gem")]},
            {"heading": "By shape", "kind": "images", "width": 40, "show_line": True,
             "button_label": "View all engagement rings", "button_url": "/shop/category/engagement-rings/",
             "items": shape_items(SHAPES, rings, "{0} engagement rings")},
            {"heading": "By style", "width": 20, "items": [
                cat(s, rings, f"{s} engagement rings", style=s) for s in
                ["Solitaire", "Halo", "Hidden Halo", "Trilogy", "Side Stone"]]},
            {"heading": "Diamonds", "width": 15, "items": [
                cat("Natural", rings, "Natural diamond engagement rings", diamond_type="Natural"),
                cat("Lab-grown", rings, "Lab-grown diamond engagement rings", diamond_type="Lab-grown")]},
            {"kind": "promo", "width": 34, "promo_text": "Crafted for your", "promo_highlight": "forever",
             "library_image": "images/craftImg-CkY35JEe.jpg", "button_label": "Shop engagement",
             "button_url": "/shop/category/engagement-rings/", "items": []},
        ],
        "Jewellery": [
            {"heading": "Earrings", "width": 50, "items": [
                cat("All earrings", "earrings"), cat("Studs", "stud-earrings"),
                cat("Hoops & drops", "hoop-and-drop-earrings"),
                cat("Halo", "earrings", "Halo earrings", style="Halo"),
                url("Design your own", "/book-appointment/?interest=Bespoke+earrings")]},
            {"heading": "Pendants", "width": 50, "items": [
                cat("All pendants", "pendants"), cat("Gemstone", "pendants", "Gemstone pendants", label="gemstone"),
                cat("Lab grown", "pendants", "Lab-grown diamond pendants", diamond_type="Lab-grown"),
                url("Design your own", "/book-appointment/?interest=Bespoke+pendant")]},
        ],
        "Diamonds": [
            {"heading": "Earth-mined diamonds", "kind": "images", "width": 40, "show_line": True,
             "button_label": "View all earth-mined", "button_url": "/shop/category/diamonds/?diamond=natural",
             "items": shape_items(SHAPES, "diamonds", "{0} earth-mined diamonds", diamond_type="Natural")},
            {"heading": "Lab-grown diamonds", "kind": "images", "width": 40, "show_line": True,
             "button_label": "View all lab-grown", "button_url": "/shop/category/diamonds/?diamond=lab-grown",
             "items": shape_items(SHAPES, "diamonds", "{0} lab-grown diamonds", diamond_type="Lab-grown")},
            {"heading": "Diamond colour", "kind": "images", "width": 38, "pictures_per_row": 4, "items": [
                cat(c, "diamonds", f"{c} diamonds", colour=c, library_image=picture("diamond", c)) for c in DIAMOND_COLOURS]},
            {"heading": "Start with a diamond", "width": 24, "items": [
                cat("Search all diamonds", "diamonds"), cat("Browse ring designs", rings), url("Bespoke design", BESPOKE)]},
            {"heading": "Discover", "width": 27, "button_label": "Shop all diamonds",
             "button_url": "/shop/category/diamonds/", "items": discover("diamonds", "diamonds", "Diamonds")},
        ],
        "Gemstones": [
            {"heading": "Search by gemstone", "kind": "images", "width": 46, "items": [
                cat(g, "gemstones", f"{g} gemstones", gemstone=g, library_image=picture("gem", g)) for g in GEMSTONES]},
            {"heading": "Search by shape", "kind": "images", "width": 40, "show_line": True,
             "button_label": "View all shapes", "button_url": "/shop/category/gemstones/",
             "items": shape_items(GEM_SHAPES, "gemstones", "{0}-cut gemstones")},
            {"heading": "Search by colour", "kind": "images", "width": 26, "pictures_per_row": 3, "items": [
                cat(c, "gemstones", f"{c} gemstones", colour=c, library_image=picture("colour", c)) for c in GEM_COLOURS]},
            {"heading": "Start with a gemstone", "width": 24, "items": [
                url("Create a ring", "/book-appointment/?interest=Create+a+gemstone+ring", icon="sparkle"),
                cat("Browse ring designs", rings), url("Bespoke design", BESPOKE)]},
            {"heading": "Discover", "width": 27, "button_label": "Shop all gemstones",
             "button_url": "/shop/category/gemstones/", "items": discover("gemstones", "gemstones", "Gemstones")},
        ],
    }


def _free_slug(Model, text, **scope):
    base = slugify(text)[:100] or "item"
    slug, n = base, 2
    while Model.objects.filter(slug=slug, **scope).exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


def _attribute(Attribute, slug, name):
    if slug == "diamond-shape":
        found = Attribute.objects.filter(is_diamond_shape=True).order_by("sort_order", "pk").first()
    else:
        found = Attribute.objects.filter(slug=slug).first() or Attribute.objects.filter(name__iexact=name).first()
    return found or Attribute.objects.create(name=name, slug=_free_slug(Attribute, slug), display="buttons",
                                             sort_order=Attribute.objects.count(), is_diamond_shape=slug == "diamond-shape")


def _values(AttributeValue, attribute, names):
    """{name: attribute value}; missing ones are added after the existing ones. A value whose name was changed in
    the dashboard is recognised by its slug (e.g. “Assher”, slug asscher), so it is not added a second time."""
    existing = list(AttributeValue.objects.filter(attribute=attribute))
    found = {v.slug.replace("-", " "): v for v in existing} | {v.value.lower(): v for v in existing}
    for name in names:
        if name.lower() not in found:
            found[name.lower()] = AttributeValue.objects.create(
                attribute=attribute, value=name, slug=_free_slug(AttributeValue, name, attribute=attribute),
                sort_order=len(existing) + len(names))
    return {name: found[name.lower()] for name in names}


def _categories(Category):
    found = {}
    for slug, (name, parent_slug) in CATEGORIES.items():
        parent = found.get(parent_slug)
        category = (Category.objects.filter(slug=slug).first()
                    or Category.objects.filter(name__iexact=name, parent=parent).first())
        found[slug] = category or Category.objects.create(
            name=name, slug=slug, parent=parent, sort_order=Category.objects.filter(parent=parent).count())
    return found


def _navigation(NavLink):
    """The eight header links in order. Links you already have are kept (only “Workshop” becomes “Our Workshop”);
    any other links of yours follow after them."""
    links = list(NavLink.objects.filter(location="header"))
    ordered = {}
    for label, address, also in NAVIGATION:
        names = {label.lower(), *(a.lower() for a in also)}
        link = next((x for x in links if x.label.strip().lower() in names), None)
        if link is None:
            link = NavLink(location="header", url=address)
        link.label = label if link.pk is None or link.label.strip().lower() != label.lower() else link.label
        ordered[label] = link
    known = {x.pk for x in ordered.values()}
    for i, link in enumerate([*ordered.values(), *(x for x in links if x.pk not in known)]):
        link.sort_order = i
        link.save()
    return ordered


def load_default_menus(get_model):
    """`get_model(app, name)`: the real models, or a migration's versions. Does nothing when a menu already exists."""
    MegaMenu, Column, Item = (get_model("megamenu", n) for n in ("MegaMenu", "MegaMenuColumn", "MegaMenuItem"))
    if MegaMenu.objects.exists():
        return 0
    Attribute, AttributeValue = get_model("products", "Attribute"), get_model("products", "AttributeValue")
    values = {slug: _values(AttributeValue, _attribute(Attribute, slug, name), names)
              for slug, (name, names) in {**ATTRIBUTES, "diamond-shape": ("Diamond Shape", SHAPES)}.items()}
    lookups = {"shape": values["diamond-shape"], "gemstone": values["gemstone"], "colour": values["stone-colour"],
               "diamond_type": values["diamond-type"], "style": values["setting-style"],
               "category": _categories(get_model("products", "Category"))}
    links = _navigation(get_model("website", "NavLink"))
    count = 0
    for label, columns in menus().items():
        menu = MegaMenu.objects.create(name=label, nav_link=links[label])
        for i, spec in enumerate(columns):
            spec = dict(spec)
            items = spec.pop("items")
            column = Column.objects.create(menu=menu, sort_order=i, **spec)
            for j, item in enumerate(items):
                fields = {k: lookups[k][v] if k in lookups else v for k, v in item.items()}
                name = item.get("page_title") or f"{label} {item['title']}"
                Item.objects.create(column=column, sort_order=j, slug=_free_slug(Item, name), **fields)
                count += 1
    return count
