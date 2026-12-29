"""The header and the footer of every page: what their templates need, for the website and for the editor's preview.

Their texts are in SiteSettings, their links in NavLink and the payment icons in PaymentIcon; what the editor adds (design,
own labels and icons, added elements) is in two rows of HomeSection. A row without changes adds nothing to the page."""
from django.utils.safestring import mark_safe

from apps.megamenu.menus import attach_mega_menus

from ..models import HomeSection, MediaAsset, NavLink, Page, PaymentIcon, SiteSettings
from . import schema
from .documents import picture_names
from .rendering import Item, Picture, item_mark
from .styles import css_of_section

HEADER, FOOTER = HomeSection.PARTS


def _pages_hidden():
    """Addresses of custom pages visitors can't open (drafts) — menu links to them are hidden."""
    return {f"/page/{slug}/" for slug in Page.objects.filter(is_published=False).values_list("slug", flat=True)} | (
        {"/about/"} if not Page.objects.filter(slug="about", is_published=True).exists() else set())


def _live_url(url, hidden_pages):
    """The address a menu link should open. Every link of the original design stays visible: a link to a
    journal article that isn't written yet opens the journal. Draft pages show a short "being prepared"
    notice with your contact details (see page_view)."""
    if url.startswith("/journal/") and url.rstrip("/") != "/journal" and not _link_is_live(url, hidden_pages):
        return "/journal/"
    return url


def _link_is_live(url, hidden_pages):
    if url in hidden_pages:
        return False
    if url.startswith("/page/"):
        slug = url.strip("/").split("/")[-1]
        return Page.objects.filter(slug=slug, is_published=True).exists()
    if url.startswith("/journal/") and url.rstrip("/") != "/journal":
        from apps.blog.models import Post

        slug = url.strip("/").split("/")[-1]
        return Post.objects.filter(slug=slug, is_published=True).exists()
    return True


class Labels:
    """The own words and icons of a part: {{ site_header.own.wish_label }}. What isn't set is the original."""

    def __init__(self, section):
        self._defaults = {f.name: f.default for f in schema.content_fields(section.kind) if f.place == "extras"}
        self._extras = section.extras or {}

    def __getitem__(self, name):
        if name not in self._defaults:
            raise KeyError(name)
        value = self._extras.get(name, self._defaults[name])
        return "" if value is None else value


def _prepare(section, site, lists, marked):
    """Everything the template asks of its section: .site, .own, .css, .css_class, .blocks_above/.blocks_below, .pictures."""
    extras, design = section.extras or {}, section.design or {}
    for name, spec in schema.KINDS[section.kind].lists:
        for row in lists[name]:
            row.item_key = getattr(row, "item_key", None) or f"{spec.prefix}{row.pk}"
            row.mark = item_mark(row.item_key, row.design, marked)
    names = set(picture_names(extras))
    assets = {a.file.name: a for a in MediaAsset.objects.filter(file__in=names)} if names else {}
    blocks = [Item(data, assets, marked) for data in extras.get("blocks", [])]
    shown = [b for b in blocks if b.is_active]
    above = section.kind == HEADER
    section.blocks_above = [b for b in shown if above or b.place == "above"]
    section.blocks_below = [] if above else [b for b in shown if b.place != "above"]
    section.assets, section.site, section.own = assets, site, Labels(section)
    section.row_logo = Picture(extras.get("row_logo", ""), assets)
    css = css_of_section(section, blocks=blocks, **lists) if section.pk else ""
    section.css = mark_safe(css.replace("</", "<\\/"))  # noqa: S308 — built from checked values only
    section.changed = bool(marked or css or extras.get("css_class"))
    section.css_class = " ".join(c for c in (extras.get("css_class"), f"hs-{section.pk}") if c)
    # Capital letters are part of the original menu; a choice under "Letters" is made by CSS, from the words as typed.
    for link in lists.get("menu", ()):
        as_typed = design.get("menu_links", {}).get("case") or link.design.get("link", {}).get("case")
        link.text = link.label if as_typed else link.label.upper()


def context(sections=None, marked=False):
    """The template variables of header and footer. `sections`: {kind: row}, with an unsaved document on it
    (documents.bind) where the editor wants to show one; `section.bound_site` holds that document's texts."""
    if sections is None:
        sections = {s.kind: s for s in HomeSection.objects.filter(kind__in=HomeSection.PARTS).order_by("-pk")}
    sections = {kind: sections.get(kind) or HomeSection(kind=kind) for kind in HomeSection.PARTS}
    site, stored, icons = SiteSettings.load(), {}, None
    for link in NavLink.objects.filter(is_active=True):
        stored.setdefault(link.location, []).append(link)
    hidden, links = _pages_hidden(), {}
    for section in sections.values():
        lists, bound = {}, getattr(section, "bound_lists", None)
        for name, spec in schema.KINDS[section.kind].lists:
            if bound is not None:
                rows = [row for row in bound[name] if row.is_active]
            elif spec.source == "links":
                rows = stored.get(spec.where, [])
            else:
                rows = list(PaymentIcon.objects.filter(is_active=True))
            lists[name] = rows
            if spec.source == "links":
                links[spec.where] = rows
                for link in rows:
                    link.url = _live_url(link.url, hidden)
            else:
                icons = rows
        _prepare(section, getattr(section, "bound_site", None) or site, lists, marked)
    attach_mega_menus([link for link in links["header"] if link.pk])
    return {"site": site, "nav_links": links, "payment_icons": icons, "site_header": sections[HEADER], "site_footer": sections[FOOTER]}
