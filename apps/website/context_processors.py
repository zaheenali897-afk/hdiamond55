from django.urls import Resolver404, resolve

from apps.cart.cart import Cart

from .homepage import parts
from .models import CustomStyle, SystemPage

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
        **parts.context(),
        "cart_count": len(Cart(request)),
        "wishlist_count": wishlist_count,
        "page_content": page_content,
        "custom_css": custom_css,
        "css_preview": css_preview,
    }


def preview(request, sections=None, marked=False):
    """The same data for the previews in the dashboard, which show the homepage with these rows as header and footer."""
    return {**parts.context(sections, marked), "custom_css": _custom_css(request, resolve("/"))[0], "page_path": "/",
            "cart_count": 2 if marked else len(Cart(request)), "wishlist_count": 1 if marked else request.user.wishlist.count()}


def hosting(request):
    """Largest upload the host accepts in one request (0 = no limit). Used by static/js/upload-limit.js."""
    from django.conf import settings
    return {"upload_request_limit": getattr(settings, "UPLOAD_REQUEST_LIMIT", 0)}
