"""What a limited staff account needs for each dashboard page (the owner may do everything).

StaffRequiredMixin asks `allowed()` before a view runs. A page that is missing here is refused for staff, so a new page is
closed until a rule is added. The owner ticks the permissions in Django admin › Users.

A rule is (to open the page, to send it). "view" is also satisfied by "change", as in Django admin. Variations and photos
are parts of their product, so they follow the product's permissions."""
from apps.website.models import HomeSection

from .resources import REGISTRY


def _same(permission):
    return permission, permission


def _crud(prefix, model, app, listing=None):
    return {listing or f"{prefix}_list": _same(f"{app}.view_{model}"), f"{prefix}_add": _same(f"{app}.add_{model}"),
            f"{prefix}_edit": _same(f"{app}.change_{model}"), f"{prefix}_delete": _same(f"{app}.delete_{model}")}


EVERY_STAFF_ACCOUNT = {"home", "password"}  # the overview leaves out what the account may not see
OWNER_ONLY = {"owner_email", "payments", "payment_provider", "payment_provider_add", "currency_add", "currency_edit"}

PRODUCT, ATTRIBUTE, SECTION = "products.change_product", "products.change_attribute", "website.change_homesection"
SETTINGS, REVIEW = "website.change_sitesettings", "products.change_review"
RULES = {
    **_crud("product", "product", "products"),
    "product_duplicate": _same("products.add_product"),
    "product_toggle": _same(PRODUCT),
    "product_colour_gallery": _same(PRODUCT),
    "variation_list": _same("products.view_product"),
    **{f"variation_{x}": _same(PRODUCT) for x in ("add", "edit", "delete", "toggle", "stock")},
    **_crud("attribute", "attribute", "products"),
    "diamond_shapes": _same(ATTRIBUTE),
    **_crud("review", "review", "products"),
    "review_status": _same(REVIEW),
    "order_list": _same("orders.view_order"),
    "order_invoice": _same("orders.view_order"),
    "customer_list": _same("auth.view_user"),
    "customer_detail": ("auth.view_user", "auth.change_user"),
    "customer_edit": _same("auth.change_user"),
    **{x: _same(SETTINGS) for x in ("site_settings", "footer_settings", "appearance", "product_page_settings")},
    "homepage": _same("website.change_homepage"),
    "home_sections": _same("website.view_homesection"),
    "home_section_add": _same("website.add_homesection"),
    "home_section_duplicate": _same("website.add_homesection"),
    "home_section_delete": _same("website.delete_homesection"),
    **{f"home_section_{x}": _same(SECTION) for x in ("order", "products", "reviews", "edit", "draft", "preview", "toggle", "move")},
    **{x: _same(SECTION) for x in ("home_publish_all", "home_preview", "home_design", "home_design_draft", "home_design_preview")},
    "system_pages": _same("website.view_systempage"),
    "system_page_edit": _same("website.change_systempage"),
    **_crud("page", "page", "website"),
    "page_toggle": _same("website.change_page"),
    **_crud("mega_menu", "megamenu", "megamenu", listing="mega_menus"),
    "mega_column_add": _same("megamenu.add_megamenucolumn"),
    "mega_column_edit": _same("megamenu.change_megamenucolumn"),
    "mega_item_add": _same("megamenu.add_megamenuitem"),
    "mega_item_edit": _same("megamenu.change_megamenuitem"),
    **{x: _same("website.change_customstyle") for x in ("css_list", "css_edit", "css_page_edit")},
    "message_list": _same("website.view_contactmessage"),
    "theme": _same("dashboard.change_dashboardtheme"),
}
del RULES["mega_menu_delete"]  # one address deletes menus, columns and items: see _by_request

# Pages where the permission depends on what is asked for.
RESOURCE_ACTIONS = {"resource_list": "view", "resource_add": "add", "resource_edit": "change", "resource_delete": "delete",
                    "resource_toggle": "change"}
MEGA_ACTIONS = {"mega_toggle": "change", "mega_move": "change", "mega_order": "change", "mega_delete": "delete"}
MEGA_MODELS = {"menu": "megamenu.{}_megamenu", "column": "megamenu.{}_megamenucolumn", "item": "megamenu.{}_megamenuitem",
               "link": "website.{}_navlink"}
ORDER_ACTIONS = {"payment": ("orders.change_order", "orders.add_payment"), "refund": ("orders.process_refund",),
                 "note": ("orders.add_ordernote",), "delete_note": ("orders.add_ordernote",)}
BY_REQUEST = {*RESOURCE_ACTIONS, *MEGA_ACTIONS, "order_detail", "message_detail", "product_bulk", "home_media", "home_header", "home_footer"}
# The header and the footer are the same data as Site settings, Menus and Payment icons
PARTS = (SECTION, SETTINGS, *(f"website.{do}_{model}" for model in ("navlink", "paymenticon") for do in ("add", "change", "delete")))
PART_PAGES = {"home_section_edit", "home_section_draft", "home_section_preview"}


def _by_request(name, kwargs, sending, data):
    """The permissions needed, or None when there is no such thing."""
    if name in RESOURCE_ACTIONS:
        resource = REGISTRY.get(kwargs.get("resource"))
        return resource and (f"{resource.model._meta.app_label}.{RESOURCE_ACTIONS[name]}_{resource.model._meta.model_name}",)
    if name in MEGA_ACTIONS:
        model = MEGA_MODELS.get(kwargs.get("kind"))
        return model and (model.format(MEGA_ACTIONS[name]),)
    action = data.get("action")
    if name == "order_detail":
        return ("orders.view_order", *(ORDER_ACTIONS.get(action, ("orders.change_order",)) if sending else ()))
    if name == "message_detail":
        if not sending:
            return ("website.view_contactmessage",)
        return ("website.delete_contactmessage" if action == "delete" else "website.change_contactmessage",)
    if name == "product_bulk":
        return ("products.delete_product" if (action or data.get("action2")) == "delete" else PRODUCT,)
    if name in ("home_header", "home_footer"):
        return PARTS
    if name == "home_media":
        return (SECTION, *(("website.delete_mediaasset",) if sending and data.get("delete") else ()))
    return None


def may_edit_parts(user):
    """Header and footer."""
    return user.is_superuser or all(has(user, permission) for permission in PARTS)


def has(user, permission):
    return user.has_perm(permission) or (".view_" in permission and user.has_perm(permission.replace(".view_", ".change_")))


def allowed(user, name, kwargs=None, sending=False, data=None):
    """May this account (which may already enter the dashboard) use the page called `name`?"""
    if user.is_superuser or name in EVERY_STAFF_ACCOUNT:
        return True
    if name in OWNER_ONLY:
        return False
    if name in BY_REQUEST:
        needed = _by_request(name, kwargs or {}, sending, data or {})
    else:
        needed = (RULES[name][sending],) if name in RULES else None
        if name in PART_PAGES and HomeSection.objects.filter(pk=(kwargs or {}).get("pk"), kind__in=HomeSection.PARTS).exists():
            needed = PARTS
    return bool(needed) and all(has(user, permission) for permission in needed)
