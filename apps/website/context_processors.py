from django.urls import Resolver404, resolve

from apps.cart.cart import Cart

from apps.megamenu.menus import attach_mega_menus

from .models import CustomStyle, NavLink, Page, PaymentIcon, SiteSettings, SystemPage

# url name -> SystemPage key (editable heading/intro/meta texts of built-in pages)
SYSTEM_PAGES = {
    "products:shop": "shop", "products:category": "category", "products:detail": "product",
    "megamenu:collection": "category",
    "blog:list": "journal", "faqs": "faq", "contact": "contact", "cart:detail": "cart",
    "orders:checkout": "checkout", "appointments:book": "appointments", "customers:account": "account",
    "customers:login": "login", "customers:register": "register", "wishlist:list": "wishlist",
}

# url name (or namespace) -> custom CSS scopes loaded on that page, besides "global"
CSS_SCOPES = {
    "home": ["home"], "products:shop": ["shop"], "products:category": ["category"], "products:detail": ["product"],
    "megamenu:collection": ["category"],
    "page": ["pages"], "about": ["pages"], "faqs": ["faq"], "contact": ["contact"],
    "blog": ["journal"], "cart": ["cart"], "orders": ["checkout"], "customers": ["account"], "wishlist": ["account", "wishlist"],
    "appointments": ["appointments"],
}


def _page_slugs_hidden():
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


def _custom_css(request, match):
    names = []
    if match:
        full = f"{match.namespace}:{match.url_name}" if match.namespace else match.url_name
        names = CSS_SCOPES.get(full) or CSS_SCOPES.get(match.namespace) or []
    scopes = ["global"] + names
    styles = list(CustomStyle.objects.filter(scope__in=scopes, page__isnull=True))
    page_slug = match.kwargs.get("slug") if match and match.url_name == "page" else ("about" if match and match.url_name == "about" else None)
    if page_slug:
        styles += list(CustomStyle.objects.filter(scope=CustomStyle.Scope.PAGE, page__slug=page_slug))
    preview_id = request.GET.get("css_preview", "")
    can_preview = request.user.is_authenticated and request.user.has_perm("website.change_customstyle")
    order = {s: i for i, s in enumerate(scopes + ["page"])}
    blocks = []
    for style in sorted(styles, key=lambda s: order.get(s.scope, 99)):
        previewing = can_preview and preview_id == str(style.pk)
        css = style.draft_css if previewing else style.css
        if style.is_active and css.strip():
            blocks.append({"scope": style.scope, "css": CustomStyle.safe(css), "preview": previewing})
    return blocks, bool(can_preview and preview_id)


def site(request):
    """Data every public page needs: settings, menus, footer links, bag and wishlist counts,
    the page's editable texts and its custom CSS."""
    if request.path.startswith(("/dashboard/", "/django-admin/")):
        return {}
    if not hasattr(request, "user") or not hasattr(request, "session"):
        # Error pages for requests stopped before the session/login middleware ran (e.g. 400 Bad Request for
        # an unknown host). Those templates are standalone; without this they crashed with a 500 error.
        return {}
    try:
        match = resolve(request.path_info)
    except Resolver404:
        match = None
    hidden = _page_slugs_hidden()
    links = {}
    for link in NavLink.objects.filter(is_active=True):
        link.url = _live_url(link.url, hidden)
        links.setdefault(link.location, []).append(link)
    attach_mega_menus(links.get("header", []))
    wishlist_count = 0
    if request.user.is_authenticated:
        wishlist_count = request.user.wishlist.count()
    page_content = None
    if match:
        key = SYSTEM_PAGES.get(f"{match.namespace}:{match.url_name}" if match.namespace else match.url_name) or (
            "account" if match.namespace == "customers" else None)
        if key:
            page_content = SystemPage.get(key)
    custom_css, css_preview = _custom_css(request, match)
    return {
        "site": SiteSettings.load(),
        "nav_links": links,
        "payment_icons": PaymentIcon.objects.filter(is_active=True),
        "cart_count": len(Cart(request)),
        "wishlist_count": wishlist_count,
        "page_content": page_content,
        "custom_css": custom_css,
        "css_preview": css_preview,
    }


def hosting(request):
    """Largest upload the host accepts in one request (0 = no limit). Used by static/js/upload-limit.js."""
    from django.conf import settings
    return {"upload_request_limit": getattr(settings, "UPLOAD_REQUEST_LIMIT", 0)}
