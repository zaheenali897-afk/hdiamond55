"""Dashboard › Homepage management: the list of sections and the editor with its live preview.

What can be edited, drafts, versions and pictures are in apps/website/homepage/. These views only check who asks,
read the request and answer. Order, show/hide and delete work at once; everything else goes through draft → publish."""
import json

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.formats import date_format
from django.utils.timesince import timesince
from django.views import View
from django.views.decorators.cache import never_cache

from apps.products.models import Category, Product, Review
from apps.website.context_processors import preview
from apps.website.homepage import documents, media, schema
from apps.website.media_files import delete_file
from apps.website.models import ContentCard, HomeDraft, HomePage, HomeRevision, HomeSection, MediaAsset, Page, SiteSettings
from apps.website.views import home_context

from .permissions import may_edit_parts
from .views import StaffRequiredMixin

PRODUCTS = HomeSection.Kind.PRODUCTS
# Product sections with start values. Everything can be changed afterwards, and any number can be added.
PRODUCT_STARTERS = {
    "engagement": ("Engagement favourites", "fa-ring", {
        "source": "featured", "layout": "row", "eyebrow": "Selected for the tray", "heading": "Engagement Favourites",
        "text": "A shortlist of settings our clients ask for most.", "button_text": "See All Engagement Rings", "button_url": "/shop/"}),
    "london": ("Fresh from London", "fa-wand-magic-sparkles", {
        "source": "new_arrivals", "layout": "side", "eyebrow": "New this season", "heading": "Fresh from London",
        "button_text": "Browse new pieces", "button_url": "/shop/?label=new"}),
    "best_sellers": ("Best sellers", "fa-award", {
        "source": "best_sellers", "layout": "row", "heading": "Best Sellers", "button_text": "Shop all", "button_url": "/shop/"}),
    "new_arrivals": ("New arrivals", "fa-star", {
        "source": "new_arrivals", "layout": "row", "heading": "New Arrivals", "button_text": "See what's new", "button_url": "/shop/?label=new"}),
    "featured": ("Featured jewellery", "fa-gem", {
        "source": "featured", "layout": "centred", "heading": "Featured Jewellery", "button_text": "Shop all", "button_url": "/shop/"}),
    "ready_to_ship": ("Ready to ship", "fa-truck-fast", {"source": "ready_to_ship", "layout": "row", "heading": "Ready to Ship"}),
}
START = {
    "custom_hero": {"content": {"section:heading": "Your heading"}},
    "custom_image_text": {"content": {"section:heading": "Your heading", "section:text": "Your text."}},
    "custom_text": {"content": {"section:heading": "Your heading", "section:text": "Your text."}},
    "custom_gallery": {"content": {"section:heading": "Gallery"}},
    "custom_banner": {"content": {"section:heading": "Your heading", "section:text": "Your text.", "section:background_colour": "#1D2B4A"}},
    "custom_products": {"content": {"section:heading": "Our collection", "section:source": "manual"}},
    "custom_cards": {"content": {"section:heading": "Your heading"}, "items": [{"row:title": f"Card {n}"} for n in (1, 2, 3)]},
    "custom_icons": {"content": {"section:heading": "Your heading"},
                     "items": [{"row:title": f"Item {n}", "row:icon": icon} for n, icon in enumerate(("line-diamond", "line-shield", "line-truck", "line-heart"), 1)]},
    "custom_faq": {"content": {"section:heading": "Questions"}, "items": [{"row:question": "Your question?", "row:answer": "Your answer."}]},
    "custom_content": {"items": [{"row:type": "heading", "row:title": "Your heading"}, {"row:type": "text", "row:text": "Your text."}]},
}


def _json(request):
    try:
        data = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _section(pk):
    """None = the design of the whole homepage."""
    return None if pk is None else get_object_or_404(HomeSection.objects.select_related("category"), pk=pk)


def _checked(request, section, sent):
    """The document the browser sent, checked. Section CSS needs the permission for Custom CSS."""
    live = documents.live_document(section)
    document, errors = documents.clean(section, sent, live)
    if section and not request.user.has_perm("website.change_customstyle"):
        document["content"]["extras:css"] = documents.current_document(section)[0]["content"]["extras:css"]
        errors.pop("content.extras:css", None)
    return document, errors


# --------------------------------------------------------------------------
# The list
# --------------------------------------------------------------------------
def _drafts(user):
    """The drafts this account may publish."""
    drafts = HomeDraft.objects.select_related("section")
    return drafts if may_edit_parts(user) else drafts.exclude(section__kind__in=HomeSection.PARTS)


def _part_rows(user):
    """The header and the footer, for the lists of the dashboard."""
    if not may_edit_parts(user):
        return []
    drafts = set(HomeDraft.objects.filter(section__kind__in=HomeSection.PARTS).values_list("section", flat=True))
    return [{"id": s.pk, "kind": s.kind, "title": str(s), "icon": schema.KINDS[s.kind].icon, "draft": s.pk in drafts, "shown": True, "part": True,
             "url": reverse("dashboard:home_section_edit", args=[s.pk])} for s in HomeSection.ensure_parts().values()]


class HomePartView(StaffRequiredMixin, View):
    """Dashboard › Header, Dashboard › Footer: opens it in the editor."""

    kind = ""

    def get(self, request):
        return redirect("dashboard:home_section_edit", pk=HomeSection.ensure_parts()[self.kind].pk)


class HomeSectionListView(StaffRequiredMixin, View):
    def get(self, request):
        HomeSection.ensure_builtins()
        home, cards = HomePage.load(), {}
        for card in ContentCard.objects.filter(is_active=True).exclude(image=""):
            cards.setdefault(card.section, card.image)
        sections = list(HomeSection.on_page.prefetch_related("images").select_related("draft"))
        for s in sections:
            kind = schema.KINDS[s.kind]
            s.icon, s.type_label = kind.icon, kind.label
            s.has_draft = hasattr(s, "draft")
            picture = {"hero": home.hero_image, "workshop": home.workshop_image, "about": home.about_image}.get(s.kind) \
                or cards.get(s.kind) or s.image or s.background_image
            if not picture and s.kind == "custom_gallery":
                picture = next((i.image for i in s.images.all()), None)
            s.thumb = picture.url if picture else ""
        return render(request, "dashboard/home_sections/list.html", {
            "sections": sections, "parts": _part_rows(request.user), "design_draft": documents.draft_of(None), "drafts": _drafts(request.user).count()})


def _renumber():
    for i, section in enumerate(HomeSection.on_page.all()):
        if section.sort_order != (i + 1) * 10:
            HomeSection.objects.filter(pk=section.pk).update(sort_order=(i + 1) * 10)


class HomeSectionMoveView(StaffRequiredMixin, View):
    def post(self, request, pk, direction):
        _renumber()
        sections = list(HomeSection.on_page.all())
        index = next((i for i, s in enumerate(sections) if s.pk == pk), None)
        if index is None:
            return redirect("dashboard:home_sections")
        target = index - 1 if direction == "up" else index + 1
        if 0 <= target < len(sections):
            a, b = sections[index], sections[target]
            with transaction.atomic():
                HomeSection.objects.filter(pk=a.pk).update(sort_order=b.sort_order)
                HomeSection.objects.filter(pk=b.pk).update(sort_order=a.sort_order)
        return redirect(reverse("dashboard:home_sections") + f"#s{pk}")


class HomeSectionToggleView(StaffRequiredMixin, View):
    def post(self, request, pk):
        section = get_object_or_404(HomeSection.on_page, pk=pk)
        section.is_visible = not section.is_visible
        section.save(update_fields=["is_visible"])
        if request.headers.get("Accept") == "application/json":
            return JsonResponse({"visible": section.is_visible})
        messages.success(request, f"“{section}” is now {'shown' if section.is_visible else 'hidden'} on the homepage.")
        return redirect(reverse("dashboard:home_sections") + f"#s{pk}")


class HomeSectionOrderView(StaffRequiredMixin, View):
    """Drag and drop: the complete new order, as order=3,1,2 (JSON answer)."""

    def post(self, request):
        try:
            pks = [int(x) for x in request.POST.get("order", "").split(",")]
        except ValueError:
            return HttpResponseBadRequest("Invalid order")
        with transaction.atomic():
            if sorted(pks) != sorted(HomeSection.on_page.values_list("pk", flat=True)):
                return HttpResponseBadRequest("The list has changed. Reload the page and try again.")
            for i, pk in enumerate(pks):
                HomeSection.objects.filter(pk=pk).update(sort_order=(i + 1) * 10)
        return JsonResponse({"ok": True})


class HomeSectionAddView(StaffRequiredMixin, View):
    """Choose a type; the new section opens in the editor. It is not on the website until it is published."""

    def get(self, request):
        return render(request, "dashboard/home_sections/add.html", {
            "kinds": [(kind, schema.KINDS[kind]) for kind in schema.ADDABLE],
            "starters": [(key, name, icon) for key, (name, icon, _) in PRODUCT_STARTERS.items()]})

    def post(self, request):
        kind, start = request.POST.get("kind", ""), None
        if starter := PRODUCT_STARTERS.get(request.POST.get("starter", "")):
            kind = PRODUCTS
            start = {"content": {"section:admin_title": starter[0], "section:hover_effect": True,
                                 **{f"section:{name}": value for name, value in starter[2].items()}}}
        if kind not in schema.ADDABLE:
            return HttpResponseBadRequest("Unknown section type")
        section = documents.add_section(kind, request.user, start or START.get(kind))
        messages.success(request, "New section added as a draft. Edit it here; customers see it after you publish.")
        return redirect("dashboard:home_section_edit", pk=section.pk)


class HomeSectionDuplicateView(StaffRequiredMixin, View):
    def post(self, request, pk):
        section = get_object_or_404(HomeSection.on_page, pk=pk)
        if section.is_builtin:
            messages.error(request, "Original sections exist once. Use “Add section” for another one.")
            return redirect("dashboard:home_sections")
        copied = documents.duplicate(section, request.user)
        messages.success(request, f"“{section}” copied. The copy is a draft until you publish it.")
        return redirect("dashboard:home_section_edit", pk=copied.pk)


class HomeSectionDeleteView(StaffRequiredMixin, View):
    def dispatch(self, request, *args, **kwargs):
        self.section = HomeSection.on_page.filter(pk=kwargs["pk"]).first()
        return super().dispatch(request, *args, **kwargs)

    def refuse(self):
        if self.section is None:
            raise Http404
        messages.error(self.request, "Built-in sections can't be deleted — hide them instead.")
        return redirect("dashboard:home_sections")

    def get(self, request, pk):
        if self.section is None or self.section.is_builtin:
            return self.refuse()
        return render(request, "dashboard/confirm_delete.html", {
            "object": self.section, "object_type": "homepage section", "cancel_url": reverse("dashboard:home_sections"),
            "note": "Only the section is deleted, with its draft and earlier versions. "
                    + ("The products stay in your shop." if self.section.shows_products else "Pictures of the library stay there.")})

    def post(self, request, pk):
        section = self.section
        if section is None or section.is_builtin:
            return self.refuse()
        name = str(section)
        files = {f.name for f in (section.image, section.background_image) if f} | {i.image.name for i in section.images.all()}
        for data in [section.extras, *section.revisions.values_list("data", flat=True), *HomeDraft.objects.filter(section=section).values_list("data", flat=True)]:
            files.update(documents.picture_names(data))
        section.delete()
        for file in files:
            delete_file(file)  # only files that nothing uses any more (library pictures stay)
        messages.success(request, f"Section “{name}” deleted.")
        return redirect("dashboard:home_sections")


# --------------------------------------------------------------------------
# The editor
# --------------------------------------------------------------------------
def _picture_info(names):
    assets = {a.file.name: a for a in MediaAsset.objects.filter(file__in=names)}
    return {name: media.info(assets[name]) if name in assets
            else {"name": name, "url": default_storage.url(name), "thumb": default_storage.url(name), "title": name.rsplit("/", 1)[-1]} for name in names}


def _product_info(products):
    products = list(products)
    visible = set(Product.objects.active().filter(pk__in=[p.pk for p in products]).values_list("pk", flat=True))
    return [{"id": p.pk, "name": p.name, "sku": p.sku, "category": p.category.name if p.category_id else "",
             "price": f"{p.price_prefix} £{p.current_price:,.2f}".strip().replace(".00", ""),
             "image": p.display_image.url if p.display_image else "", "visible": p.pk in visible} for p in products]


def _review_info(reviews):
    return [{"id": r.pk, "name": f"{r.rating}★ {r.title or r.body[:60]}", "category": f"{r.display_name} · {r.product.name}", "visible": True} for r in reviews]


def _links():
    """Addresses of this website, offered while typing a link."""
    links = [("/", "Homepage"), ("/shop/", "Shop"), ("/book-appointment/", "Book appointment"), ("/contact/", "Contact"), ("/journal/", "Journal"), ("/faqs/", "FAQs")]
    links += [(c.get_absolute_url() if hasattr(c, "get_absolute_url") else reverse("products:category", args=[c.slug]), c.name)
              for c in Category.objects.filter(is_active=True)[:60]]
    links += [(p.get_absolute_url(), p.title) for p in Page.objects.filter(is_published=True)[:40]]
    return links


INTRO = {  # a note above the settings of a section: text, link text, link
    "site_header": ("The header is on every page. The panels that open under a menu link are edited on their own page.", "Mega menu", "dashboard:mega_menus", ()),
    "site_footer": ("The footer is on every page. Phone, email, address and opening hours are the ones of", "Site settings", "dashboard:site_settings", ()),
    "shapes": ("New shapes are added in the catalogue; here you change how they look on the homepage.", "Diamond shapes", "dashboard:diamond_shapes", ()),
    "testimonials": ("Only approved reviews are shown, in the customers' own words.", "Reviews", "dashboard:review_list", ()),
    "faq": ("These questions are also on the FAQ page.", "", "", ()),
    "categories": ("Categories themselves are managed in the catalogue.", "Categories", "dashboard:resource_list", ("categories",)),
    "global": ("The starting design of every section. An element's own design always wins over it.", "Custom CSS", "dashboard:css_list", ()),
}


def _versions(section):
    revisions = list(HomeRevision.objects.filter(section=section).select_related("created_by")[:HomeRevision.KEEP])
    live = documents.fingerprint(documents.live_document(section)) if revisions else ""
    return [{"id": r.pk, "when": date_format(timezone.localtime(r.created_at), "j M Y, H:i"), "note": r.note, "by": str(r.created_by or ""),
             # the newest one, unless the live version was changed elsewhere since
             "live": n == 0 and documents.fingerprint(r.data) == live} for n, r in enumerate(revisions)]


def _editor_data(request, section):
    """Everything the editor needs for one section (None: the design of the whole homepage)."""
    document, draft = documents.current_document(section)
    kind, pk = documents.kind_of(section), section.pk if section else None
    items = document["items"]
    ids = {name: [i["values"].get(f"row:{name}") for i in items if i["values"].get(f"row:{name}")] for name in ("product", "review")}
    pictures = set(documents.picture_names(document)) | {i["origin"]["image"] for i in items if i.get("origin", {}).get("image")}
    url = lambda name: reverse(f"dashboard:home_{'section' if pk else 'design'}_{name}", args=[pk] if pk else [])  # noqa: E731
    text, link, name, args = INTRO.get(kind.replace("custom_testimonials", "testimonials"), ("", "", "", ()))
    return {
        **schema.for_editor(kind), "id": pk, "title": str(section) if section else "Homepage design",
        "document": document, "pictures": _picture_info(pictures),
        "products": {p["id"]: p for p in _product_info(Product.objects.filter(pk__in=ids["product"]).select_related("category").prefetch_related("images"))},
        "reviews": {r["id"]: r for r in _review_info(Review.objects.filter(pk__in=ids["review"]).select_related("product", "user"))},
        "blank": {name: documents.blank_item(kind, name) for name in schema.collections(kind)},
        "state": {"draft": f"Draft from {timesince(draft.updated_at)} ago, not published" if draft else "", "new": bool(section and section.is_draft),
                  "stale": documents.is_stale(section, draft), "visible": not section or section.is_visible,
                  "about": ("On every page" if section.is_part else "Original section" if section.is_builtin else schema.KINDS[kind].label) if section else "For every section at once"},
        "intro": {"text": text, "link": link, "url": reverse(name, args=args) if name else ""}, "versions": _versions(section),
        "sections": [{"id": s.pk, "title": str(s), "icon": schema.KINDS[s.kind].icon, "shown": s.is_visible and not s.is_draft,
                      "draft": hasattr(s, "draft"), "url": reverse("dashboard:home_section_edit", args=[s.pk])}
                     for s in HomeSection.on_page.select_related("draft")],
        "parts": _part_rows(request.user), "part": bool(section and section.is_part),
        "locked": sorted(documents.with_mega_menu()) if kind == "site_header" else [],  # links that can't be deleted
        "designDraft": documents.draft_of(None) is not None,
        "urls": {"draft": url("draft"), "preview": url("preview"), "duplicate": reverse("dashboard:home_section_duplicate", args=[pk]) if pk else "", "delete": reverse("dashboard:home_section_delete", args=[pk]) if pk else ""},
    }


@method_decorator(never_cache, name="dispatch")
class HomeEditorView(StaffRequiredMixin, View):
    """The editor. With Accept: application/json only the data of a section, for switching to it without a new page."""

    def get(self, request, pk=None):
        HomeSection.ensure_builtins()
        editor = _editor_data(request, _section(pk))
        if request.headers.get("Accept") == "application/json":
            return JsonResponse(editor)
        return render(request, "dashboard/home_sections/editor.html", {
            "editor": editor, "line_icons": schema.LINE_ICONS, "links": _links(),
            "shared": {  # the same for every section
                "categories": [[c.pk, str(c)] for c in Category.objects.all()], "canCss": request.user.has_perm("website.change_customstyle"),
                "design": reverse("dashboard:home_design"), "add": reverse("dashboard:home_section_add"), "order": reverse("dashboard:home_section_order"),
                "toggle": reverse("dashboard:home_section_toggle", args=[0]), "media": reverse("dashboard:home_media"),
                "products": reverse("dashboard:home_section_products"), "reviews": reverse("dashboard:home_section_reviews")}})


class HomeDraftView(StaffRequiredMixin, View):
    """POST (JSON) action = save | publish | discard | restore. Nothing but “publish” changes the website."""

    http_method_names = ["post"]

    def post(self, request, pk=None):
        section, data = _section(pk), _json(request)
        action = data.get("action")
        name = f"“{section}”" if section else "The homepage design"
        if action == "discard":
            documents.discard(section)
            return JsonResponse({"ok": True, "message": "Draft discarded. You see the live version again."})
        if action == "restore":
            revision = get_object_or_404(HomeRevision, pk=data.get("revision") if str(data.get("revision")).isdigit() else 0, section=section)
            documents.restore(section, revision, request.user)
            return JsonResponse({"ok": True, "message": f"The version of {timesince(revision.created_at)} ago is now your draft. Check it, then publish it."})
        if action not in ("save", "publish"):
            return JsonResponse({"error": "Unknown action"}, status=400)
        if not isinstance(data.get("document"), dict):
            return JsonResponse({"error": "Your changes did not arrive completely. Please try again."}, status=400)
        document, errors = _checked(request, section, data.get("document"))
        if errors:
            return JsonResponse({"error": "Please correct the marked fields first.", "errors": errors}, status=400)
        if action == "save":
            draft = documents.save_draft(section, document, request.user)
            return JsonResponse({"ok": True, "draft": draft is not None})
        try:
            documents.publish(section, document, request.user, str(data.get("note") or ""), force=data.get("force") is True)
        except documents.StaleDraft:
            return JsonResponse({"stale": True, "error": "The live version was changed after you started this draft (for example under Homepage "
                                 "settings or Site settings). Publishing replaces those changes; they are kept under Earlier versions."}, status=409)
        return JsonResponse({"ok": True, "message": f"{name} is published. Customers see it now."})


class HomePublishAllView(StaffRequiredMixin, View):
    """Publish every draft together: all of them, or none when one has a mistake."""

    http_method_names = ["post"]

    def post(self, request):
        drafts = list(_drafts(request.user))
        try:
            with transaction.atomic():
                for draft in drafts:
                    draft.refresh_from_db(fields=["data", "base"])  # publishing the header can change the footer's draft: they share the phone number
                    document, errors = documents.clean(draft.section, draft.data)
                    where = draft.section or "Whole homepage design"
                    if errors:
                        raise ValidationError(f"“{where}” has a field to correct: {next(iter(errors.values()))} Nothing was published.")
                    try:
                        documents.publish(draft.section, document, request.user)
                    except documents.StaleDraft:
                        raise ValidationError(f"“{where}” was also changed elsewhere. Open it and publish it there. Nothing was published.") from None
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            messages.success(request, f"{len(drafts)} draft(s) published. Customers see them now." if drafts else "There is nothing to publish.")
        return redirect("dashboard:home_sections")


def _bound(section, home, document=None):
    """The section as its draft (or this document) shows it. `home` collects the shared texts."""
    if document is None:
        document, draft = documents.current_document(section)
        if draft is None:
            return section
    return documents.bind(section, document, home)


def _around(request, home, instead=None, editing=False, show=("site_header", "site_footer")):
    """The template variables of the header and the footer in a preview, with their drafts (or `instead`, as in _all_sections)."""
    rows = HomeSection.ensure_parts()
    for section in rows.values():
        document = (instead or {}).get(section.pk)
        if document is None and may_edit_parts(request.user) and documents.draft_of(section):
            document = documents.current_document(section)[0]
        if document is not None:
            section.bound_site = SiteSettings.load()
            documents.bind(section, document, home, section.bound_site)
    return {**preview(request, rows, marked=editing), "show_parts": show}


def _all_sections(home, instead=None):
    """Every section of the homepage with its draft; `instead` = {pk: document} for unsaved changes."""
    out = []
    for section in HomeSection.on_page.select_related("category").prefetch_related("images"):
        document = (instead or {}).get(section.pk)
        if section.is_visible or document is not None:
            out.append(_bound(section, home, document))
    return out


@method_decorator(never_cache, name="dispatch")
class HomeSectionPreviewView(StaffRequiredMixin, View):
    """The section as customers would see it, for staff only. GET: with its draft. POST (JSON): with the unsaved document
    of the editor, alone or (whole) in the homepage; answers {"html", "errors"}. Nothing is saved."""

    template_name = "frontend/section_preview.html"

    def get(self, request, pk=None):
        home = HomePage.load()
        if pk is None:
            home.design = documents.current_document(None)[0]["design"]
            sections, show = _all_sections(home), HomeSection.PARTS
        else:
            section = _section(pk)
            sections, show = ([], [section.kind]) if section.is_part else ([_bound(section, home)], [])
        return render(request, self.template_name, {**_around(request, home, show=show), **home_context(request.user, sections, home)})

    def post(self, request, pk=None):
        section, data = _section(pk), _json(request)
        document, errors = _checked(request, section, data.get("document"))
        home, part, whole = HomePage.load(), section is not None and section.is_part, section is None or bool(data.get("whole"))
        home.design = document["design"] if section is None else documents.current_document(None)[0]["design"]
        instead = {section.pk: document} if section else {}
        if whole:
            sections = _all_sections(home, instead)
        else:
            sections = [] if part else [_bound(section, home, document)]
        around = _around(request, home, instead, editing=True, show=HomeSection.PARTS if whole else [section.kind])
        response = render(request, self.template_name, {**around, **home_context(request.user, sections, home, editing=True)})
        return JsonResponse({"html": response.content.decode(), "errors": errors})


@method_decorator(never_cache, name="dispatch")
class HomePreviewView(StaffRequiredMixin, View):
    """The complete homepage with all drafts, in its own tab. Staff only."""

    def get(self, request):
        home = HomePage.load()
        sections = _all_sections(home)
        home.design = documents.current_document(None)[0]["design"]
        return render(request, "frontend/home_preview.html", {**_around(request, home), **home_context(request.user, sections, home)})


class HomeProductPickerView(StaffRequiredMixin, View):
    """Products to choose from in a section (JSON): search by name, SKU or category."""

    LIMIT = 40

    def get(self, request):
        products = Product.objects.select_related("category").prefetch_related("images").order_by("name", "pk")
        if q := request.GET.get("q", "").strip()[:80]:
            products = products.filter(Q(name__icontains=q) | Q(sku__icontains=q) | Q(category__name__icontains=q))
        found = list(products[:self.LIMIT + 1])
        return JsonResponse({"more": len(found) > self.LIMIT, "products": _product_info(found[:self.LIMIT])})


class HomeReviewPickerView(StaffRequiredMixin, View):
    """Approved reviews to choose from (JSON). Reviews are only shown, never changed, here."""

    LIMIT = 40

    def get(self, request):
        reviews = Review.objects.approved().select_related("product", "user").order_by("-created_at")
        if q := request.GET.get("q", "").strip()[:80]:
            reviews = reviews.filter(Q(title__icontains=q) | Q(body__icontains=q) | Q(product__name__icontains=q))
        found = list(reviews[:self.LIMIT + 1])
        return JsonResponse({"more": len(found) > self.LIMIT, "products": _review_info(found[:self.LIMIT])})


class HomeMediaView(StaffRequiredMixin, View):
    """The picture library (JSON). GET: list. POST: file=… uploads, use=<name> takes over a picture that the website
    already uses, cutout=<name> makes a copy without the white background, delete=<id> removes one that nothing uses."""

    PAGE = 60

    def get(self, request):
        q = request.GET.get("q", "").strip().lower()[:80]
        page = max(1, int(request.GET["page"])) if request.GET.get("page", "").isdigit() else 1
        if request.GET.get("from") == "website":
            names = sorted(n for n in media.website_pictures() if q in n.lower())
            found = names[(page - 1) * self.PAGE:page * self.PAGE + 1]
            pictures = [{"name": n, "title": n.rsplit("/", 1)[-1], "thumb": default_storage.url(n), "url": default_storage.url(n)} for n in found]
        else:
            assets = MediaAsset.objects.filter(Q(name__icontains=q) | Q(file__icontains=q)) if q else MediaAsset.objects.all()
            pictures = [media.info(a) for a in assets[(page - 1) * self.PAGE:page * self.PAGE + 1]]
        return JsonResponse({"pictures": pictures[:self.PAGE], "more": len(pictures) > self.PAGE})

    def post(self, request):
        if request.POST.get("delete"):
            asset = get_object_or_404(MediaAsset, pk=request.POST["delete"] if request.POST["delete"].isdigit() else 0)
            if not media.remove(asset):
                return JsonResponse({"error": "This picture is still used on the website, in a draft or in an earlier version, so it was not deleted."}, status=409)
            return JsonResponse({"ok": True})
        try:
            if request.POST.get("cutout"):
                asset = media.cut_out(request.POST["cutout"])
            else:
                asset = media.adopt(request.POST["use"]) if request.POST.get("use") else media.add_upload(request.FILES.get("file"))
        except ValidationError as error:
            return JsonResponse({"error": " ".join(error.messages)}, status=400)
        return JsonResponse({"picture": media.info(asset)})
