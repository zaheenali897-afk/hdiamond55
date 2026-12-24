"""Dashboard: homepage builder, website pages, custom CSS, dashboard theme, contact messages and password."""
from django.contrib import messages

from apps.dashboard.form_errors import report_form_errors
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.db import transaction
from django.db.models import Max, Q
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.generic import ListView

from apps.products.models import Product
from apps.website.models import (
    ContactMessage, CustomStyle, CustomStyleRevision, HomeSection, Page, SystemPage,
)
from apps.website.views import home_context

from .forms import (
    PRODUCT_CARD_FIELDS, CustomStyleForm, DashboardThemeForm, HomeSectionForm, HomeSectionImageFormSet,
    PageBlockFormSet, PageForm, StyledFormMixin, SystemPageForm,
)
from .home_cards import card_rows, posted_cards, save_cards, saved_cards
from .models import DashboardTheme
from .views import StaffPermissionMixin, StaffRequiredMixin

# Which built-in section's texts live in which part of Dashboard › Homepage texts, and which cards it has.
SECTION_HELP = {
    "hero": ("Hero banner", None),
    "features": (None, "features"),
    "begin": ("Section headings", "begin"),
    "make": ("Section headings", "make"),
    "styles": ("Section headings", "styles"),
    "shapes": ("Section headings", None),
    "favourites": ("Engagement favourites (Homepage product cards)", None),
    "workshop": ("Workshop section", None),
    "new": ("New this season (Homepage product cards)", None),
    "promo": (None, "promo"),
    "visit": ("Plan your visit banner", None),
    "making": ("The making path", "making"),
    "about": ("About / London jewellery house", None),
    "faq": ("FAQ section", None),
}


# --------------------------------------------------------------------------
# Homepage sections (order, visibility, backgrounds, custom sections)
# --------------------------------------------------------------------------
class HomeSectionListView(StaffRequiredMixin, View):
    def get(self, request):
        HomeSection.ensure_builtins()
        sections = list(HomeSection.objects.prefetch_related("images"))
        for s in sections:
            s.help_texts, s.help_cards = SECTION_HELP.get(s.kind, (None, None))
            if s.shows_products:
                s.card_count = s.cards().filter(is_active=True).count()
        return render(request, "dashboard/home_sections/list.html", {"sections": sections})


def _renumber():
    for i, section in enumerate(HomeSection.objects.all()):
        if section.sort_order != (i + 1) * 10:
            HomeSection.objects.filter(pk=section.pk).update(sort_order=(i + 1) * 10)


class HomeSectionMoveView(StaffRequiredMixin, View):
    def post(self, request, pk, direction):
        _renumber()
        sections = list(HomeSection.objects.all())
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
        section = get_object_or_404(HomeSection, pk=pk)
        section.is_visible = not section.is_visible
        section.save(update_fields=["is_visible"])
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
            if sorted(pks) != sorted(HomeSection.objects.values_list("pk", flat=True)):
                return HttpResponseBadRequest("The list has changed. Reload the page and try again.")
            for i, pk in enumerate(pks):
                HomeSection.objects.filter(pk=pk).update(sort_order=(i + 1) * 10)
        return JsonResponse({"ok": True})


# Start values for a new product section. Everything can be changed in the form, and any number can be added.
SECTION_STARTERS = {
    "engagement": ("Engagement Favourites", "fa-ring", {
        "source": "featured", "layout": "row", "eyebrow": "Selected for the tray", "heading": "Engagement Favourites",
        "text": "A shortlist of settings our clients ask for most.", "button_text": "See All Engagement Rings",
        "button_url": "/shop/"}),
    "london": ("Fresh from London", "fa-wand-magic-sparkles", {
        "source": "new_arrivals", "layout": "side", "eyebrow": "New this season", "heading": "Fresh from London",
        "button_text": "Browse new pieces", "button_url": "/shop/?label=new"}),
    "best_sellers": ("Best Sellers", "fa-award", {
        "source": "best_sellers", "layout": "row", "heading": "Best Sellers", "button_text": "Shop all",
        "button_url": "/shop/"}),
    "new_arrivals": ("New Arrivals", "fa-star", {
        "source": "new_arrivals", "layout": "row", "heading": "New Arrivals", "button_text": "See what's new",
        "button_url": "/shop/?label=new"}),
    "featured": ("Featured Jewellery", "fa-gem", {
        "source": "featured", "layout": "centred", "heading": "Featured Jewellery", "button_text": "Shop all",
        "button_url": "/shop/"}),
    "ready_to_ship": ("Ready to Ship", "fa-truck-fast", {
        "source": "ready_to_ship", "layout": "row", "heading": "Ready to Ship"}),
    "custom": ("Custom Product Collection", "fa-layer-group", {"source": "manual", "layout": "row"}),
}
FORM_GROUPS = [
    ("Section", ["kind", "admin_title", "is_visible", "sort_order", "anchor"]),
    ("Texts and button", ["eyebrow", "heading", "text", "button_text", "button_url"]),
    ("Products", ["source", "category", "product_limit"]),
    ("Layout", ["layout", "columns_desktop", "columns_tablet", "columns_mobile", "spacing"]),
    ("Colours and background", ["background_colour", "text_colour", "background_image"]),
]


class HomeSectionFormView(StaffRequiredMixin, View):
    template_name = "dashboard/home_sections/form.html"

    def get_object(self):
        pk = self.kwargs.get("pk")
        if pk:
            return get_object_or_404(HomeSection, pk=pk)
        products = HomeSection.Kind.PRODUCTS
        starting = self.request.GET.get("type") in SECTION_STARTERS or self.request.POST.get("kind") == products
        return HomeSection(kind=products if starting else HomeSection.Kind.CUSTOM_IMAGE_TEXT)

    def render_form(self, form, formset, obj, cards=None):
        help_texts, help_cards = SECTION_HELP.get(obj.kind, (None, None))
        context = {"form": form, "formset": formset, "object": obj, "help_texts": help_texts, "help_cards": help_cards,
                   "starters": [(key, name, icon) for key, (name, icon, _) in SECTION_STARTERS.items()]}
        if obj.shows_products:
            context.update(
                groups=[(title, [form[n] for n in names if n in form.fields]) for title, names in FORM_GROUPS],
                card_options=[form[n] for n in PRODUCT_CARD_FIELDS],
                card_rows=card_rows(saved_cards(obj) if cards is None else cards))
        return render(self.request, self.template_name, context)

    def formset_for(self, obj, data=None, files=None):
        if obj.kind == HomeSection.Kind.PRODUCTS or (obj.pk and obj.kind != HomeSection.Kind.CUSTOM_GALLERY):
            return None
        return HomeSectionImageFormSet(data, files, instance=obj, prefix="images")

    def get(self, request, pk=None):
        obj = self.get_object()
        initial = {}
        if not obj.pk:
            initial["sort_order"] = (HomeSection.objects.aggregate(m=Max("sort_order"))["m"] or 0) + 10
            starter = SECTION_STARTERS.get(request.GET.get("type"))
            if starter:
                initial.update({"admin_title": starter[0], "hover_effect": True, **starter[2]})
        return self.render_form(HomeSectionForm(instance=obj, initial=initial), self.formset_for(obj), obj)

    def post(self, request, pk=None):
        obj = self.get_object()
        is_new = obj.pk is None
        form = HomeSectionForm(request.POST, request.FILES, instance=obj)
        kind = obj.kind if obj.pk else request.POST.get("kind")
        gallery = kind == HomeSection.Kind.CUSTOM_GALLERY
        formset = HomeSectionImageFormSet(request.POST, request.FILES, instance=obj, prefix="images") if gallery else None
        cards, remove, skipped = posted_cards(obj, request.POST) if obj.shows_products else ([], [], [])
        if not form.is_valid() or (formset is not None and not formset.is_valid()):
            report_form_errors(request, form, formset)
            return self.render_form(form, formset, obj, cards)
        with transaction.atomic():
            obj = form.save()
            if formset is not None:
                formset.instance = obj
                formset.save()
            save_cards(obj, cards, remove)
        for product in skipped:
            messages.warning(request, f"“{product}” is already in this section, so it was not added twice.")
        messages.success(request, f"Section “{obj}” {'added' if is_new else 'saved'}. The homepage is updated.")
        if "save_continue" in request.POST or (is_new and gallery):
            return redirect("dashboard:home_section_edit", pk=obj.pk)
        return redirect(reverse("dashboard:home_sections") + f"#s{obj.pk}")


@method_decorator(never_cache, name="dispatch")
class HomeSectionPreviewView(StaffRequiredMixin, View):
    """One section as customers would see it. GET: as saved (also when it is hidden). POST: with the settings and
    products now in the form, without saving anything."""

    def page(self, section, home=None):
        return render(self.request, "frontend/section_preview.html", home_context(self.request.user, [section], home))

    def get(self, request, pk):
        return self.page(get_object_or_404(HomeSection.objects.prefetch_related("images"), pk=pk))

    def post(self, request, pk=None):
        section = get_object_or_404(HomeSection, pk=pk) if pk else HomeSection(kind=request.POST.get("kind", ""))
        if not pk and not (section.kind.startswith("custom_") and section.kind in HomeSection.Kind.values):
            return HttpResponseBadRequest("Unknown section type")
        cards = posted_cards(section, request.POST)[0] if section.shows_products else None
        form = HomeSectionForm(request.POST, instance=section)  # new pictures appear after saving
        if not form.is_valid():
            return render(request, "dashboard/home_sections/preview_errors.html", {"form": form})
        section = form.instance
        if cards is not None:
            section.chosen_cards = cards
        return self.page(section, form.edited_home() if form.row else None)


class HomeProductPickerView(StaffRequiredMixin, View):
    """Products to choose from in a section (JSON): search by name, SKU or category."""

    LIMIT = 40

    def get(self, request):
        products = Product.objects.select_related("category").prefetch_related("images").order_by("name", "pk")
        if q := request.GET.get("q", "").strip()[:80]:
            products = products.filter(Q(name__icontains=q) | Q(sku__icontains=q) | Q(category__name__icontains=q))
        found = list(products[:self.LIMIT + 1])
        visible = set(Product.objects.active().filter(pk__in=[p.pk for p in found]).values_list("pk", flat=True))
        return JsonResponse({"more": len(found) > self.LIMIT, "products": [{
            "id": p.pk, "name": p.name, "sku": p.sku, "category": p.category.name if p.category_id else "",
            "price": f"{p.price_prefix} £{p.current_price:,.2f}".strip().replace(".00", ""),
            "image": p.display_image.url if p.display_image else "", "visible": p.pk in visible,
        } for p in found[:self.LIMIT]]})


class HomeSectionDeleteView(StaffRequiredMixin, View):
    def get(self, request, pk):
        obj = get_object_or_404(HomeSection, pk=pk)
        if obj.is_builtin:
            messages.error(request, "Built-in sections can't be deleted — hide them instead.")
            return redirect("dashboard:home_sections")
        return render(request, "dashboard/confirm_delete.html", {
            "object": obj, "object_type": "homepage section",
            "note": "Only the section and its cards are deleted. The products stay in your shop." if obj.shows_products else "",
            "cancel_url": reverse("dashboard:home_sections")})

    def post(self, request, pk):
        obj = get_object_or_404(HomeSection, pk=pk)
        if obj.is_builtin:
            messages.error(request, "Built-in sections can't be deleted — hide them instead.")
            return redirect("dashboard:home_sections")
        name = str(obj)
        for image in obj.images.all():
            image.image.delete(save=False)
        for field in (obj.image, obj.background_image):
            if field:
                field.delete(save=False)
        obj.delete()
        messages.success(request, f"Section “{name}” deleted.")
        return redirect("dashboard:home_sections")


# --------------------------------------------------------------------------
# Built-in page texts (shop, product, journal, FAQ, contact …)
# --------------------------------------------------------------------------
class SystemPageListView(StaffRequiredMixin, View):
    def get(self, request):
        pages = [SystemPage.get(key) for key, _ in SystemPage.Key.choices]
        return render(request, "dashboard/system_pages/list.html", {"pages": pages})


class SystemPageEditView(StaffRequiredMixin, View):
    template_name = "dashboard/system_pages/form.html"

    def get(self, request, key):
        page = self.get_page(key)
        return render(request, self.template_name, {"form": SystemPageForm(instance=page), "object": page})

    def get_page(self, key):
        if key not in SystemPage.Key.values:
            from django.http import Http404
            raise Http404
        return SystemPage.get(key)

    def post(self, request, key):
        page = self.get_page(key)
        form = SystemPageForm(request.POST, request.FILES, instance=page)
        if not form.is_valid():
            report_form_errors(request, form)
            return render(request, self.template_name, {"form": form, "object": page})
        form.save()
        messages.success(request, f"{page} saved. The website is updated.")
        return redirect("dashboard:system_pages")


# --------------------------------------------------------------------------
# Custom pages (about, privacy, terms … plus any page you create) with content blocks
# --------------------------------------------------------------------------
class PageListView(StaffRequiredMixin, ListView):
    template_name = "dashboard/pages/list.html"
    context_object_name = "pages"

    def get_queryset(self):
        qs = Page.objects.all().order_by("title")
        if q := self.request.GET.get("q", "").strip():
            qs = qs.filter(title__icontains=q)
        return qs


class PageFormView(StaffRequiredMixin, View):
    template_name = "dashboard/pages/form.html"

    def get_object(self):
        pk = self.kwargs.get("pk")
        return get_object_or_404(Page, pk=pk) if pk else Page(is_published=False)

    def render_form(self, form, formset, obj):
        return render(self.request, self.template_name, {"form": form, "formset": formset, "object": obj})

    def get(self, request, pk=None):
        obj = self.get_object()
        return self.render_form(PageForm(instance=obj), PageBlockFormSet(instance=obj, prefix="blocks"), obj)

    def post(self, request, pk=None):
        obj = self.get_object()
        is_new = obj.pk is None
        form = PageForm(request.POST, request.FILES, instance=obj)
        formset = PageBlockFormSet(request.POST, request.FILES, instance=obj, prefix="blocks")
        if not (form.is_valid() and formset.is_valid()):
            report_form_errors(request, form, formset)
            return self.render_form(form, formset, obj)
        with transaction.atomic():
            obj = form.save()
            formset.instance = obj
            formset.save()
        messages.success(request, f"Page “{obj.title}” {'created' if is_new else 'saved'}.")
        if "save_continue" in request.POST:
            return redirect("dashboard:page_edit", pk=obj.pk)
        return redirect("dashboard:page_list")


class PageDeleteView(StaffRequiredMixin, View):
    def get(self, request, pk):
        obj = get_object_or_404(Page, pk=pk)
        return render(request, "dashboard/confirm_delete.html", {
            "object": obj, "object_type": "page", "cancel_url": reverse("dashboard:page_list"),
            "note": "Menu links pointing to this page are hidden automatically once it is gone."})

    def post(self, request, pk):
        obj = get_object_or_404(Page, pk=pk)
        title = obj.title
        obj.delete()
        messages.success(request, f"Page “{title}” deleted.")
        return redirect("dashboard:page_list")


class PageToggleView(StaffRequiredMixin, View):
    def post(self, request, pk):
        obj = get_object_or_404(Page, pk=pk)
        obj.is_published = not obj.is_published
        obj.save(update_fields=["is_published", "updated_at"])
        messages.success(request, f"“{obj.title}” is now {'published' if obj.is_published else 'a draft (hidden)'}.")
        return redirect("dashboard:page_list")


# --------------------------------------------------------------------------
# Custom CSS (draft → preview → publish, with revisions)
# --------------------------------------------------------------------------
PREVIEW_URLS = {
    "global": "/", "home": "/", "shop": "/shop/", "category": "/shop/", "product": "/shop/", "pages": None,
    "journal": "/journal/", "faq": "/faqs/", "contact": "/contact/", "cart": "/bag/", "account": "/account/",
    "appointments": "/book-appointment/", "dashboard": "/dashboard/",
}


class CustomStyleListView(StaffPermissionMixin, View):
    permission_required = "website.change_customstyle"

    def get(self, request):
        existing = {(s.scope, s.page_id): s for s in CustomStyle.objects.select_related("page")}
        rows = []
        for scope, label in CustomStyle.Scope.choices:
            if scope == CustomStyle.Scope.PAGE:
                continue
            rows.append({"scope": scope, "label": label, "style": existing.get((scope, None))})
        page_rows = [{"page": p, "style": existing.get(("page", p.pk))} for p in Page.objects.order_by("title")]
        return render(request, "dashboard/css/list.html", {"rows": rows, "page_rows": page_rows})


class CustomStyleEditView(StaffPermissionMixin, View):
    permission_required = "website.change_customstyle"
    template_name = "dashboard/css/form.html"

    def get_style(self):
        scope = self.kwargs["scope"]
        if scope not in CustomStyle.Scope.values:
            from django.http import Http404
            raise Http404
        if scope == CustomStyle.Scope.PAGE:
            page = get_object_or_404(Page, pk=self.kwargs.get("page_pk"))
            style, _ = CustomStyle.objects.get_or_create(scope=scope, page=page)
        else:
            style, _ = CustomStyle.objects.get_or_create(scope=scope, page=None)
        return style

    def preview_url(self, style):
        if style.scope == CustomStyle.Scope.PAGE:
            base = style.page.get_absolute_url()
        elif style.scope == CustomStyle.Scope.PAGES:
            page = Page.objects.filter(is_published=True).first()
            base = page.get_absolute_url() if page else "/"
        elif style.scope == CustomStyle.Scope.PRODUCT:
            from apps.products.models import Product
            product = Product.objects.active().first()
            base = product.get_absolute_url() if product else "/shop/"
        elif style.scope == CustomStyle.Scope.CATEGORY:
            from apps.products.models import Category
            cat = Category.objects.filter(is_active=True).first()
            base = reverse("products:category", args=[cat.slug]) if cat else "/shop/"
        else:
            base = PREVIEW_URLS.get(style.scope) or "/"
        return f"{base}?css_preview={style.pk}"

    def render_form(self, form, style):
        return render(self.request, self.template_name, {
            "form": form, "style": style, "preview_url": self.preview_url(style),
            "revisions": style.revisions.select_related("created_by")[:15]})

    def get(self, request, **kwargs):
        style = self.get_style()
        return self.render_form(CustomStyleForm(instance=style), style)

    def post(self, request, **kwargs):
        style = self.get_style()
        action = request.POST.get("action", "save")
        if action == "revert":
            rev = get_object_or_404(CustomStyleRevision, pk=request.POST.get("revision"), style=style)
            style.draft_css = rev.css
            style.updated_by = request.user
            style.save(update_fields=["draft_css", "updated_by", "updated_at"])
            messages.success(request, "That version was loaded into the draft. Preview it, then publish to make it live.")
            return redirect(request.path)
        if action == "reset":
            # Remove all custom CSS here. The live CSS is kept under "Earlier versions" so this can be undone.
            if style.css:
                CustomStyleRevision.objects.create(style=style, css=style.css, created_by=request.user)
            style.css, style.draft_css, style.updated_by = "", "", request.user
            style.published_at = timezone.now()
            style.save(update_fields=["css", "draft_css", "updated_by", "published_at", "updated_at"])
            messages.success(request, "Custom CSS reset — this part of the site now shows your original design. "
                                      "The previous CSS is saved under “Earlier versions” if you need it back.")
            return redirect(request.path)
        if action == "discard":
            style.draft_css = style.css
            style.save(update_fields=["draft_css", "updated_at"])
            messages.success(request, "Draft changes discarded — the draft now matches the live CSS.")
            return redirect(request.path)
        form = CustomStyleForm(request.POST, instance=style)
        if not form.is_valid():
            report_form_errors(request, form)
            return self.render_form(form, style)
        style = form.save(commit=False)
        style.updated_by = request.user
        if action == "publish":
            if style.css and style.css != style.draft_css:
                CustomStyleRevision.objects.create(style=style, css=style.css, created_by=request.user)
            style.css = style.draft_css
            style.published_at = timezone.now()
            messages.success(request, "CSS published — it is live now.")
        else:
            messages.success(request, "Draft saved. Use “Preview” to check it; visitors don't see it until you publish.")
        style.save()
        if action == "preview":
            return redirect(self.preview_url(style))
        return redirect(request.path)


# --------------------------------------------------------------------------
# Dashboard theme colours (dashboard only — never the public website)
# --------------------------------------------------------------------------
class DashboardThemeView(StaffPermissionMixin, View):
    permission_required = "dashboard.change_dashboardtheme"
    template_name = "dashboard/theme.html"

    def get(self, request):
        return render(request, self.template_name, {"form": DashboardThemeForm(instance=DashboardTheme.load()),
                                                    "defaults": DashboardTheme.VARIABLES})

    def post(self, request):
        theme = DashboardTheme.load()
        if request.POST.get("action") == "reset":
            theme.reset()
            messages.success(request, "Dashboard colours reset to the original theme.")
            return redirect("dashboard:theme")
        form = DashboardThemeForm(request.POST, instance=theme)
        if not form.is_valid():
            report_form_errors(request, form)
            return render(request, self.template_name, {"form": form, "defaults": DashboardTheme.VARIABLES})
        form.save()
        messages.success(request, "Dashboard colours saved.")
        return redirect("dashboard:theme")


# --------------------------------------------------------------------------
# Contact form messages
# --------------------------------------------------------------------------
class ContactMessageListView(StaffRequiredMixin, ListView):
    template_name = "dashboard/messages/list.html"
    context_object_name = "items"
    paginate_by = 25

    def get_queryset(self):
        qs = ContactMessage.objects.all()
        if self.request.GET.get("unread") == "1":
            qs = qs.filter(is_read=False)
        return qs.order_by("-created_at")


class ContactMessageDetailView(StaffRequiredMixin, View):
    def get(self, request, pk):
        item = get_object_or_404(ContactMessage, pk=pk)
        if not item.is_read:
            item.is_read = True
            item.save(update_fields=["is_read"])
        return render(request, "dashboard/messages/detail.html", {"item": item})

    def post(self, request, pk):
        item = get_object_or_404(ContactMessage, pk=pk)
        if request.POST.get("action") == "delete":
            item.delete()
            messages.success(request, "Message deleted.")
            return redirect("dashboard:message_list")
        item.is_read = False
        item.save(update_fields=["is_read"])
        messages.success(request, "Marked as unread.")
        return redirect("dashboard:message_list")


# --------------------------------------------------------------------------
# Password
# --------------------------------------------------------------------------
class StyledPasswordChangeForm(StyledFormMixin, PasswordChangeForm):
    pass


class PasswordChangeView(StaffRequiredMixin, View):
    template_name = "dashboard/password.html"

    def get(self, request):
        return render(request, self.template_name, {"form": StyledPasswordChangeForm(request.user)})

    def post(self, request):
        form = StyledPasswordChangeForm(request.user, request.POST)
        if not form.is_valid():
            report_form_errors(request, form, intro="Your password was not changed — please fix:")
            return render(request, self.template_name, {"form": form})
        user = form.save()  # hashed with Django's password hasher
        update_session_auth_hash(request, user)  # stay signed in
        messages.success(request, "Your password was changed.")
        return redirect("dashboard:password")
