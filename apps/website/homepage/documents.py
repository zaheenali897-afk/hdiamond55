"""Everything about one homepage section as ONE document: what the editor shows, what a draft and an earlier version hold.

    {"content": {"home:hero_heading": "…", …},            fields, by the names of schema.py
     "design":  {"heading": {"colour": "#…", "size": {"d": 40}}, …},
     "items":   [{"key": "12", "values": {"row:title": "…"}, "design": {"image": {"bg": "#…"}}}, …],
     "blocks":  [ … ]}                                     elements added to the section, built like items

Every element's design is stored under its own key, and every item has a design of its own, so changing one of them
cannot change another. {"order": ["title", "image"]} in a design is the order of the elements inside.

The live version is not kept as a document: it is in the normal tables (HomePage, HomeSection, ContentCard, FAQ …), which
the rest of the dashboard uses too. The header and the footer of the website are two such sections with several lists of
links instead of "items"; their texts are in SiteSettings, so the pages Site settings and Menus show the same values.
    live_document()   tables → document
    clean()           whatever the browser sent → a valid document, and the mistakes to show
    bind()            document → unsaved objects, for the preview
    publish()         document → tables, in one transaction, with the previous version kept
`section` is None for the design of the whole homepage."""
import copy
import hashlib
import json
import re
import uuid

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from apps.megamenu.links import is_safe_url
from apps.products.models import Category, Product, Review
from apps.products.shapes import shape_values

from ..models import FAQ, ContentCard, HomeDraft, HomePage, HomeProductCard, HomeRevision, HomeSection, HomeSectionImage, MediaAsset, NavLink, PaymentIcon, SiteSettings
from . import schema
from .custom_css import CssError, scoped

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
KEY = re.compile(r"^[A-Za-z0-9-]{1,40}$")
ICON = re.compile(r"^(fa-[a-z0-9-]+ )*fa-[a-z0-9-]+$|^line-[a-z]+$")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
ROWS = {"cards": ContentCard, "faqs": FAQ, "gallery": HomeSectionImage, "products": HomeProductCard, "links": NavLink, "icons": PaymentIcon}


class StaleDraft(Exception):
    """The live version was changed elsewhere after the draft was started."""


class InvalidDocument(Exception):
    def __init__(self, errors):
        super().__init__("; ".join(errors.values()))
        self.errors = errors


def kind_of(section):
    return section.kind if section else "global"


def new_key():
    return "n" + uuid.uuid4().hex[:12]


# --------------------------------------------------------------------------
# Tables → document
# --------------------------------------------------------------------------
def rows_of(section, spec=None):
    """The database rows behind a section's items (or another list of it), in their order on the page."""
    spec = spec or schema.KINDS[section.kind].items
    source = spec.source
    if source == "links":
        return list(NavLink.objects.filter(location=spec.where))
    if source == "icons":
        return list(PaymentIcon.objects.all())
    if source == "cards":
        return list(ContentCard.objects.filter(section=section.kind))
    if source == "faqs":
        order = [value for value, _ in FAQ.Group.choices]
        return sorted(FAQ.objects.all(), key=lambda f: (order.index(f.group) if f.group in order else 9, f.sort_order, f.pk))
    if source == "gallery":
        return list(section.images.all()) if section.pk else []
    if source == "products":
        return list(section.cards())
    return None


def _plain(value):
    """A model value as JSON: pictures by name, relations by id."""
    if hasattr(value, "field") and hasattr(value, "storage"):
        return value.name or ""
    return value


def item_of_row(row, spec):
    values = {}
    for field in spec.fields:
        if field.place == "row":
            values[field.store] = getattr(row, "product_id") if field.name == "product" else _plain(getattr(row, field.name))
        else:
            values[field.store] = (getattr(row, "extras", None) or {}).get(field.name, field.default if field.default is not None else _empty(field))
    return {"key": f"{spec.prefix}{row.pk}", "values": values, "design": copy.deepcopy(row.design or {})}


def _empty(field):
    return {"bool": False, "number": field.min, "product": None, "category": None, "review": None}.get(field.type, "")


def blank_item(kind, collection="items"):
    spec = schema.collections(kind)[collection]
    return {"key": new_key(), "design": {},
            "values": {f.store: f.default if f.default is not None else _empty(f) for f in spec.fields}}


def shape_items(stored):
    """The shapes strip: every active diamond shape once (with the owner's changes for this strip), and own extra ones."""
    shapes = {f"shape-{s.pk}": s for s in shape_values()}
    out = [copy.deepcopy(i) for i in stored if not i["key"].startswith("shape-") or i["key"] in shapes]
    known = {i["key"] for i in out}
    for key, shape in shapes.items():
        if key not in known:
            item = blank_item("shapes")
            item["key"] = key
            out.append(item)
    for item in out:
        if item["key"] in shapes:
            shape = shapes[item["key"]]
            item["origin"] = {"title": shape.name, "image": shape.image.name if shape.image else "", "slug": shape.slug}
    return out


def stored_items(section):
    items = (section.extras or {}).get("items", [])
    if section.kind == "shapes":
        return shape_items(items)
    return copy.deepcopy(items)


def _merge(shared, own):
    """The shared design of an element with the element's own values over it, control by control and screen by screen."""
    out = copy.deepcopy(shared)
    for name, value in own.items():
        out[name] = {**out[name], **value} if isinstance(value, dict) and isinstance(out.get(name), dict) else copy.deepcopy(value)
    return out


def unshare(document):
    """Until V14 there was a design for “all banners” (cards, questions …) at once, which every item inherited. Items now have
    only their own design: hand the shared values out to them, so everything looks the same but nothing is shared any more.
    Only items that the website fills in by itself (e.g. the newest products) keep one design: there is no item to give it to."""
    design = document["design"]
    if document["items"]:
        for name in [n for n in design if n.startswith("items_")]:
            shared = design.pop(name)
            for item in document["items"]:
                item["design"][name[6:]] = _merge(shared, item["design"].get(name[6:], {}))
    return row_position(document)


def row_position(document):
    """The position of two buttons in one row is the position of the row (until V14 it was kept with each button)."""
    design = document["design"]
    for name in ("button2", "button1"):
        if isinstance(design.get(name), dict) and "align" in design[name]:
            row = design.get("buttons") if isinstance(design.get("buttons"), dict) else {}
            design["buttons"] = {"align": design[name].pop("align"), **row}
            if not design[name]:
                del design[name]
    return document


def with_mega_menu():
    """The header links (their keys) that open a mega menu. The editor hides them, but can't delete them: the menu would be lost."""
    from apps.megamenu.models import MegaMenu  # it needs this app's models
    return {f"link-{pk}" for pk in MegaMenu.objects.filter(nav_link__location="header").values_list("nav_link", flat=True)}


def live_document(section, home=None):
    if section is None:
        return {"content": {}, "design": copy.deepcopy((home or HomePage.load()).design or {}), "items": [], "blocks": []}
    owners = {"section": section, "site": SiteSettings.load()} if section.is_part else {"home": home or HomePage.load(), "section": section}
    content = {}
    for field in schema.content_fields(section.kind):
        if field.place == "extras":
            content[field.store] = (section.extras or {}).get(field.name, field.default if field.default is not None else _empty(field))
        else:
            owner = owners[field.place]
            value = getattr(owner, f"{field.name}_id") if field.type == "category" else _plain(getattr(owner, field.name))
            content[field.store] = ("" if value is None else str(value)) if field.type == "select" else value
    spec, items = schema.KINDS[section.kind].items, []
    if spec:
        rows = rows_of(section)
        items = stored_items(section) if rows is None else [item_of_row(row, spec) for row in rows]
    blocks = copy.deepcopy((section.extras or {}).get("blocks", []))
    lists = {name: [item_of_row(row, spec) for row in rows_of(section, spec)] for name, spec in schema.KINDS[section.kind].lists}
    return unshare({"content": content, "design": copy.deepcopy(section.design or {}), "items": items, **lists, "blocks": blocks})


def fingerprint(document):
    plain = {**document, "items": [{k: v for k, v in i.items() if k != "origin"} for i in document["items"]]}
    if not plain.get("blocks"):  # versions from before there were added elements
        plain.pop("blocks", None)
    return hashlib.sha256(json.dumps(plain, sort_keys=True, default=str).encode()).hexdigest()


# --------------------------------------------------------------------------
# Checking what the browser sent
# --------------------------------------------------------------------------
class _Checker:
    def __init__(self, section, base):
        self.section, self.errors = section, {}
        self.pictures = set(picture_names(base))
        self.known = None

    def picture_exists(self, name):
        if name in self.pictures:
            return True
        if self.known is None:  # one query for all of them, only when something new was chosen
            self.known = set(MediaAsset.objects.values_list("file", flat=True))
            if self.section is not None:
                for data in self.section.revisions.values_list("data", flat=True):
                    self.known.update(picture_names(data))
        return name in self.known

    def value(self, field, value, path):
        """(valid?, value)"""
        def wrong(message):
            self.errors[path] = message
            return False, None

        kind = field.type
        if kind == "bool":
            return True, value in (True, "true", "on", 1, "1")
        if kind == "number":
            try:
                value = int(value)
            except (TypeError, ValueError):
                return wrong(f"{field.label}: enter a whole number.")
            return (True, value) if field.min <= value <= field.max else wrong(f"{field.label}: choose {field.min} to {field.max}.")
        if kind in ("product", "category", "review"):
            if value in (None, ""):
                return wrong(f"Choose a {kind}.") if field.required else (True, None)
            objects = {"product": Product.objects, "category": Category.objects, "review": Review.objects.approved()}[kind]
            if not str(value).isdigit() or not objects.filter(pk=value).exists():
                return wrong(f"This {kind} no longer exists" + (" or is not approved." if kind == "review" else "."))
            return True, int(value)
        value = "" if value is None else value
        if not isinstance(value, (str, int)):
            return wrong(f"{field.label}: not a valid value.")
        value = CONTROL.sub("", str(value)).replace("\r\n", "\n").replace("\r", "\n").strip()
        if kind not in ("textarea", "css"):
            value = value.replace("\n", " ")
        if not value:
            return wrong(f"{field.label}: please fill this in.") if field.required else (True, "")
        if kind == "select":
            return (True, value) if value in [str(c[0]) for c in field.choices] else wrong(f"{field.label}: choose one of the options.")
        if kind == "image":
            return (True, value) if self.picture_exists(value) else wrong(f"{field.label}: choose a picture from the library.")
        limit = schema.max_length(field)
        if len(value) > limit:
            return wrong(f"{field.label}: please use at most {limit} characters (now {len(value)}).")
        if kind == "web" and not re.match(r"^https?://[^\s/]+\.[^\s]+$", value):
            return wrong(f"{field.label}: enter the complete address, starting with https://.")
        if kind == "email":
            try:
                validate_email(value)
            except ValidationError:
                return wrong(f"{field.label}: enter a valid email address.")
        if kind == "url" and not is_safe_url(value):
            return wrong("Use an address on this website (e.g. /shop/), or one starting with https://, mailto: or tel:. Spaces are not allowed.")
        if kind == "colour" and not HEX.match(value):
            return wrong(f"{field.label}: use a colour code like #1D2B4A.")
        if kind == "icon" and not ICON.match(value):
            return wrong("Choose an icon from the list, or type a Font Awesome class such as fa-solid fa-ring.")
        if kind == "slug":
            if not re.match(r"^[A-Za-z0-9_-]+$", value):
                return wrong(f"{field.label}: use letters, numbers and dashes only.")
            if HomeSection.objects.filter(anchor=value).exclude(pk=self.section.pk).exists():
                return wrong("Another section already uses this address.")
        if kind == "classes" and not re.match(r"^[A-Za-z_][\w-]*( +[A-Za-z_][\w-]*)*$", value):
            return wrong(f"{field.label}: use letters, numbers, - and _.")
        if kind == "css":
            try:
                scoped(value, ".x")
            except CssError as error:
                return wrong(str(error))
        return True, value

    def fields(self, fields, sent, base, path):
        out = {}
        for field in fields:
            out[field.store] = base.get(field.store, field.default if field.default is not None else _empty(field))
            if field.store in sent:
                valid, value = self.value(field, sent[field.store], f"{path}{field.store}")
                if valid:
                    out[field.store] = value
        return out

    def control(self, control, value, path):
        def wrong(message):
            self.errors[path] = f"{control['label']}: {message}"

        kind = control["type"]
        if value in (None, ""):
            return None
        if kind == "bool":
            return True if value in (True, "true", 1) else None
        if kind == "number":
            try:
                value = round(float(value), 2)
                if not control["min"] <= value <= control["max"]:  # also false for “not a number”
                    raise ValueError
            except (TypeError, ValueError, OverflowError):
                return wrong(f"choose {control['min']} to {control['max']}.")
            return int(value) if value == int(value) else value
        if kind == "colour":
            return value if isinstance(value, str) and HEX.match(value) else wrong("use a colour code like #1D2B4A.")
        if kind == "select":
            return value if value in [c[0] for c in control["choices"]] else wrong("choose one of the options.")
        if kind == "image":
            return value if isinstance(value, str) and self.picture_exists(value) else wrong("choose a picture from the library.")
        if kind == "focus":
            try:
                x, y = (round(float(v)) for v in value)
            except (TypeError, ValueError, OverflowError):
                return wrong("choose a point in the picture.")
            return [x, y] if 0 <= x <= 100 and 0 <= y <= 100 else wrong("choose a point in the picture.")

    def order(self, movable, sent):
        """The elements' own order, or nothing when it is the normal one."""
        if not isinstance(sent, list):
            return None
        order = list(dict.fromkeys(k for k in sent if isinstance(k, str) and k in movable))
        order += [k for k in movable if k not in order]
        return order if order != list(movable) else None

    def design(self, elements, sent, path, movable=()):
        out = {}
        if isinstance(sent, dict) and (order := self.order(movable, sent.get("order"))):
            out["order"] = order
        for element in elements:
            values = sent.get(element.key) if isinstance(sent, dict) else None
            if not element.style or not isinstance(values, dict):
                continue
            clean = {}
            for control in schema.STYLE[element.style]:
                value, where = values.get(control["name"]), f"{path}{element.key}.{control['name']}"
                if control["dev"]:
                    if isinstance(value, dict):
                        per_device = {d: self.control(control, value.get(d), f"{where}.{d}") for d in "dtm"}
                        if per_device := {d: v for d, v in per_device.items() if v is not None}:
                            clean[control["name"]] = per_device
                elif (value := self.control(control, value, where)) is not None:
                    clean[control["name"]] = value
            if clean:
                out[element.key] = clean
        return out

    def items(self, kind, sent, base, collection="items"):
        spec, out, seen, products = schema.collections(kind)[collection], [], set(), set()
        before = {i["key"]: i for i in base}
        if len(sent) > spec.limit:
            self.errors[collection] = f"{spec.label}: at most {spec.limit}."
        for item in sent[:spec.limit]:
            if not isinstance(item, dict) or not isinstance(item.get("values"), dict):
                continue
            key = str(item.get("key", ""))
            if not KEY.match(key) or key in seen:
                key = new_key()
            seen.add(key)
            values = self.fields(spec.fields, item["values"], before.get(key, {}).get("values", {}), f"{collection}.{key}.")
            if spec.source == "products" and kind == "custom_products":
                if values["row:product"] in products:
                    self.errors[f"items.{key}.row:product"] = "This product is already in the section."
                products.add(values["row:product"])
            for field in spec.fields:  # also when the browser left a required value out
                if field.required and values[field.store] in (None, ""):
                    self.errors.setdefault(f"{collection}.{key}.{field.store}", f"{field.label}: please fill this in.")
            clean = {"key": key, "values": values, "design": self.design(spec.elements, item.get("design"), f"{collection}.{key}.design.", spec.order)}
            if origin := before.get(key, {}).get("origin"):
                clean["origin"] = origin
            out.append(clean)
        if kind == "shapes" and collection == "items":  # a shape of the shop can be hidden here, not lost
            out += [i for i in base if i["key"].startswith("shape-") and i["key"] not in seen]
        if collection == "menu" and set(before) - seen:
            kept = with_mega_menu()
            out += [i for i in base if i["key"] in kept and i["key"] not in seen]
        return out


def clean(section, sent, base=None):
    """(valid document, {path: mistake}). A wrong value is replaced by the one of `base` (normally the live version),
    so the preview still works while something is being typed."""
    base = base or live_document(section)
    kind = kind_of(section)
    check = _Checker(section, base)
    sent = copy.deepcopy(sent) if isinstance(sent, dict) else {}
    if isinstance(sent.get("design"), dict):
        row_position(sent)
    content = sent.get("content") if isinstance(sent.get("content"), dict) else {}
    document = {
        "content": check.fields(schema.content_fields(kind), content, base["content"], "content."),
        "design": check.design([schema.section_element(kind), *schema.elements_of(kind)] if section else schema.elements_of(kind),
                               sent["design"] if "design" in sent else base["design"], "design.", schema.KINDS[kind].order),
        "items": [], "blocks": [],
    }
    for name in schema.collections(kind):
        document[name] = check.items(kind, sent[name], base.get(name, []), name) if isinstance(sent.get(name), list) else base.get(name, [])
    unshare(document)
    _check_together(kind, document, check.errors)
    return document, check.errors


def _check_together(kind, document, errors):
    content = document["content"]
    for field in schema.content_fields(kind):
        if field.type == "url" and field.store.endswith("_url"):
            text = next((s for s in (field.store[:-4] + "_text",) if s in content), None)
            if text and content[text] and not content[field.store]:
                errors.setdefault(f"content.{field.store}", "Enter the address the button opens, e.g. /shop/.")
    if content.get("section:source") == HomeSection.Source.CATEGORY and not content.get("section:category"):
        errors.setdefault("content.section:category", "Choose the category to show.")


def picture_names(data):
    """Every picture named in documents, items or extras (any nesting)."""
    names = _picture_fields()
    if isinstance(data, dict):
        for key, value in data.items():
            if key in names and isinstance(value, str):
                if value:
                    yield value
            else:
                yield from picture_names(value)
    elif isinstance(data, list):
        for value in data:
            yield from picture_names(value)


def _picture_fields():
    if not hasattr(_picture_fields, "names"):
        fields = [f for k in schema.KINDS if k != "global"
                  for f in [*schema.content_fields(k), *(f for spec in schema.collections(k).values() for f in spec.fields)] if f.type == "image"]
        _picture_fields.names = {"bg_image"} | {f.store for f in fields} | {f.name for f in fields if f.place == "extras"}
    return _picture_fields.names


# --------------------------------------------------------------------------
# Document → objects and tables
# --------------------------------------------------------------------------
def _set(owner, field, value):
    if field.type == "category":
        setattr(owner, f"{field.name}_id", value)
    elif field.type == "select" and field.name.startswith("columns_"):
        setattr(owner, field.name, int(value) if value else None)
    else:
        setattr(owner, field.name, value)


def bind(section, document, home, site=None):
    """Put a document on these objects without saving them. The templates then show it (section.bound_items / .bound_lists)."""
    extras = {}
    for field in schema.content_fields(section.kind):
        value = document["content"][field.store]
        if field.place == "extras":
            if value != (field.default if field.default is not None else _empty(field)):
                extras[field.name] = value
        else:
            _set({"home": home, "site": site}.get(field.place, section), field, value)
    spec = schema.KINDS[section.kind].items
    if spec and spec.source not in ROWS:
        extras["items"] = [{k: v for k, v in item.items() if k != "origin"} for item in document["items"]]
    if document.get("blocks"):
        extras["blocks"] = document["blocks"]
    section.extras, section.design = extras, document["design"]
    section.bound_items = document["items"]
    if spec and spec.source == "products":
        section.chosen_cards = [_row(section, item) for item in document["items"]]
    section.bound_lists = {name: [_row(section, item, spec=spec) for item in document[name]] for name, spec in schema.KINDS[section.kind].lists}
    return section


def _row(section, item, row=None, spec=None):
    """The database row of an item (not saved)."""
    spec = spec or schema.KINDS[section.kind].items
    if row is None:
        row = ROWS[spec.source]()
        if spec.source == "links":
            row.location = spec.where
            number = item["key"].removeprefix(spec.prefix)
            row.pk = int(number) if number.isdigit() else None  # finds its mega menu in the preview
        elif spec.source == "cards":
            row.section = section.kind
        elif spec.source == "gallery":
            row.section = section
        elif spec.source == "products":
            if section.kind in HomeSection.PRODUCT_ROWS:
                row.section = section.kind
            else:
                row.home_section = section
    extras = {}
    for field in spec.fields:
        value = item["values"][field.store]
        if field.place == "extras":
            if value not in ("", None, False):
                extras[field.name] = value
        elif field.name == "product":
            row.product_id = value
        else:
            setattr(row, field.name, value)
    if spec.source == "cards":
        row.extras = extras
    row.design, row.item_key = item["design"], item["key"]
    return row


def _write(section, document, home):
    """The live version becomes this document. Files are never deleted: earlier versions may use them."""
    owner, place = (SiteSettings.load(), "site") if section.is_part else (home, "home")
    bind(section, document, home, owner if section.is_part else None)
    names = [f.name for f in schema.content_fields(section.kind) if f.place == place]
    if names:
        owner.save(update_fields=names)
    section.is_draft = False
    section.save()
    for name, spec in schema.collections(section.kind).items():
        if spec.source in ROWS:
            document = {**document, name: _write_rows(section, document[name], spec)}
    return document


def _write_rows(section, items, spec):
    old = {f"{spec.prefix}{row.pk}": row for row in rows_of(section, spec)}
    keep = {item["key"] for item in items}
    ROWS[spec.source].objects.filter(pk__in=[row.pk for key, row in old.items() if key not in keep]).delete()
    saved = []
    for n, item in enumerate(items):
        row = _row(section, item, old.get(item["key"]), spec)
        if item["key"] not in old:
            row.pk = None  # a link that was deleted since: a new row
        row.sort_order = n
        row.save()
        saved.append({**item, "key": f"{spec.prefix}{row.pk}"})
    return saved


def draft_of(section):
    return HomeDraft.objects.filter(section=section).first()


def current_document(section, home=None):
    """(document for the editor, draft or None): the draft when there is one, else the live version."""
    live = live_document(section, home)
    draft = draft_of(section)
    if draft is None:
        return live, None
    document, _ = clean(section, draft.data, live)
    return document, draft


def is_stale(section, draft, home=None):
    return draft is not None and draft.base != fingerprint(live_document(section, home))


def save_draft(section, document, user):
    """Keep unpublished changes. Nothing on the website changes. A draft equal to the live version is not kept."""
    live = live_document(section)
    draft = draft_of(section)
    if fingerprint(document) == fingerprint(live) and not (section and section.is_draft):
        discard(section)
        return None
    draft = draft or HomeDraft(section=section, base=fingerprint(live))
    draft.data, draft.updated_by = document, user
    draft.save()
    return draft


def discard(section):
    HomeDraft.objects.filter(section=section).delete()


@transaction.atomic
def publish(section, document, user, note="", force=False):
    """Make a document live. The version that was live until now is kept as well, also when it was changed elsewhere."""
    home = HomePage.objects.select_for_update().get(pk=HomePage.load().pk)
    if section is not None:
        section = HomeSection.objects.select_for_update().get(pk=section.pk)
    draft = draft_of(section)
    if not force and is_stale(section, draft, home):
        raise StaleDraft
    before = live_document(section, home)
    revisions = HomeRevision.objects.filter(section=section)
    latest = revisions.first()
    if not (section and section.is_draft) and (latest is None or fingerprint(latest.data) != fingerprint(before)):
        HomeRevision.objects.create(section=section, data=before, note="Before this version" if latest is None else "Changed elsewhere in the dashboard")
    if section is None:
        home.design = document["design"]
        home.save(update_fields=["design"])
    else:
        others = _drafts_beside(section)
        document = _write(section, document, home)
        for other in others:
            _keep_up(other, before["content"], document["content"])
    revision = HomeRevision.objects.create(section=section, data=document, created_by=user, note=note[:80])
    old = list(revisions.values_list("pk", flat=True)[HomeRevision.KEEP:])
    HomeRevision.objects.filter(pk__in=old).delete()
    discard(section)
    return revision


def _drafts_beside(section):
    """The phone number is in the header and in the footer: the other one's draft, unless it is outdated for another reason."""
    if not section.is_part:
        return []
    drafts = HomeDraft.objects.filter(section__kind__in=HomeSection.PARTS).exclude(section=section).select_related("section")
    return [d for d in drafts if not is_stale(d.section, d)]


def _keep_up(draft, before, now):
    """A draft that didn't touch the shared value takes over the new one; a draft that did is outdated now, and says so."""
    mine = draft.data["content"]
    shared = [k for k in now if k.startswith("site:") and k in mine and before[k] != now[k]]
    if shared and all(mine[k] in (before[k], now[k]) for k in shared):
        mine.update({k: now[k] for k in shared})
        draft.base = fingerprint(live_document(draft.section))
        draft.save(update_fields=["data", "base"])


def restore(section, revision, user):
    """Load an earlier version into the draft. It can be previewed first; publishing makes it live."""
    document, _ = clean(section, revision.data)
    live = live_document(section)
    HomeDraft.objects.update_or_create(section=section, defaults={
        "data": document, "base": fingerprint(live), "updated_by": user, "updated_at": timezone.now()})
    return document


@transaction.atomic
def duplicate(section, user):
    """A copy of a section that was added in the dashboard, as an unpublished draft right below it."""
    document, _ = current_document(section)
    document = copy.deepcopy(document)
    document["content"]["section:anchor"] = ""
    document["content"]["section:admin_title"] = f"{section} (copy)"[:120]
    for item in [*document["items"], *document["blocks"]]:
        item["key"] = new_key()
    copied = add_section(section.kind, user, after=section)
    HomeDraft.objects.filter(section=copied).update(data=document)
    return copied


@transaction.atomic
def add_section(kind, user, start=None, after=None):
    """A new section. It is not on the website until it is published."""
    order = list(HomeSection.on_page.all())
    section = HomeSection.objects.create(kind=kind, is_draft=True, sort_order=(len(order) + 1) * 10)
    order.insert(order.index(after) + 1 if after else len(order), section)
    for n, other in enumerate(order):
        if other.sort_order != (n + 1) * 10:
            HomeSection.objects.filter(pk=other.pk).update(sort_order=(n + 1) * 10)
    section.refresh_from_db()
    live = live_document(section)
    document = copy.deepcopy(live)
    document["content"].update((start or {}).get("content", {}))
    for values in (start or {}).get("items", []):
        item = blank_item(kind)
        item["values"].update(values)
        document["items"].append(item)
    document["design"] = (start or {}).get("design", {})
    HomeDraft.objects.create(section=section, data=document, base=fingerprint(live), updated_by=user)
    return section

