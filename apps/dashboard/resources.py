"""
Sections of the dashboard that follow the same "list / add / edit / delete" pattern.

Each Resource below describes one table: which columns to show, what can be searched
and filtered, and which fields appear on the form. The generic views in views.py read
this list, so adding a new manageable table is just one more entry here.
"""
from dataclasses import dataclass, field

from django.urls import reverse

from apps.appointments.models import Appointment
from apps.blog.models import Post
from apps.orders.models import Coupon
from apps.products.models import Category, DiamondShape, MetalColour, RingSize, StoneOption, Tag
from apps.website.models import FAQ, ContentCard, HomeProductCard, NavLink, PaymentIcon

from .forms import AppointmentAdminForm, CategoryForm
from .forms_megamenu import NavLinkForm


@dataclass
class Resource:
    slug: str
    model: type
    title: str
    singular: str
    icon: str
    fields: list
    columns: list                      # [(attribute, label), ...]
    search: list = field(default_factory=list)
    filters: list = field(default_factory=list)   # model field names
    toggles: list = field(default_factory=list)   # boolean fields switchable from the list
    can_add: bool = True
    ordering: tuple = ()
    intro: str = ""
    public_url: object = None          # callable(obj) -> url or None
    select_related: tuple = ()
    form_class: object = None


def _list(*cols):
    return list(cols)


RESOURCES = [
    Resource(
        slug="categories", model=Category, title="Categories", singular="category", icon="fa-layer-group",
        fields=["name", "slug", "parent", "description", "image", "sort_order", "is_active", "show_in_menu"],
        columns=_list(("image", ""), ("name", "Name"), ("parent", "Parent"), ("product_count", "Products"),
                      ("sort_order", "Order"), ("is_active", "Active"), ("show_in_menu", "In menu")),
        search=["name"], filters=["is_active", "parent"], toggles=["is_active", "show_in_menu"],
        ordering=("sort_order", "name"), select_related=("parent",),
        intro="Group your products. Each category gets its own page at /shop/category/<slug>/.",
        public_url=lambda o: reverse("products:category", args=[o.slug]), form_class=CategoryForm,
    ),
    Resource(
        slug="colours", model=MetalColour, title="Metal colours", singular="metal colour", icon="fa-palette",
        fields=["name", "slug", "hex_code", "swatch_image", "image_file", "sort_order", "is_active"],
        columns=_list(("swatch", ""), ("name", "Name"), ("hex_code", "Colour"), ("sort_order", "Order"), ("is_active", "Active")),
        search=["name"], toggles=["is_active"], ordering=("sort_order", "name"),
        intro="Upload a round swatch image, or just set a colour code.",
    ),
    Resource(
        slug="shapes", model=DiamondShape, title="Diamond shapes", singular="diamond shape", icon="fa-diamond",
        fields=["name", "slug", "image", "image_file", "sort_order", "is_active"],
        columns=_list(("image", ""), ("name", "Name"), ("sort_order", "Order"), ("is_active", "Active")),
        search=["name"], toggles=["is_active"], ordering=("sort_order", "name"),
        intro="Shown in the “Shape is the first decision” strip and as a shop filter.",
    ),
    Resource(
        slug="stones", model=StoneOption, title="Stone options", singular="stone option", icon="fa-gem",
        fields=["name", "description", "image", "price", "sort_order", "is_active"],
        columns=_list(("image", ""), ("name", "Stone"), ("price", "Added price"), ("sort_order", "Order"),
                      ("is_active", "Active")),
        search=["name", "description"], toggles=["is_active"], ordering=("sort_order", "name"),
        intro="Centre stones customers choose with “Choose your stone” on a product page. Tick which stones each "
              "product offers in its edit page (Metal, stone & sizes). The added price is included in the bag price.",
    ),
    Resource(
        slug="tags", model=Tag, title="Tags", singular="tag", icon="fa-hashtag",
        fields=["name", "slug"], columns=_list(("name", "Tag"), ("slug", "Slug")),
        search=["name"], ordering=("name",),
        intro="Product tags. You can also type tags straight into a product (comma separated).",
    ),
    Resource(
        slug="sizes", model=RingSize, title="Ring sizes", singular="ring size", icon="fa-ring",
        fields=["name", "slug", "sort_order", "is_active"],
        columns=_list(("name", "Size"), ("sort_order", "Order"), ("is_active", "Active")),
        search=["name"], toggles=["is_active"], ordering=("sort_order", "name"),
    ),
    Resource(
        slug="coupons", model=Coupon, title="Coupons", singular="coupon", icon="fa-ticket",
        fields=["code", "kind", "value", "minimum_order", "valid_from", "valid_until", "usage_limit", "is_active"],
        columns=_list(("code", "Code"), ("label", "Discount"), ("minimum_order", "Min. order £"), ("valid_until", "Expires"),
                      ("usage", "Used"), ("is_active", "Active")),
        search=["code"], filters=["is_active", "kind"], toggles=["is_active"], ordering=("-created_at",),
        intro="Discount codes customers can enter in their bag or at checkout.",
    ),
    Resource(
        slug="appointments", model=Appointment, title="Appointments", singular="appointment", icon="fa-calendar-check",
        fields=["name", "email", "phone", "kind", "date", "time", "interest", "message", "status", "staff_note"],
        columns=_list(("date", "Date"), ("time", "Time"), ("name", "Name"), ("kind", "Type"), ("interest", "Interest"),
                      ("phone", "Phone"), ("status", "Status")),
        search=["name", "email", "phone", "interest"], filters=["status", "kind"], ordering=("-date", "time"),
        intro="Requests from the “Book appointment” page. Update the status as you confirm them: the customer is emailed "
              "when it changes to Confirmed.",
        form_class=AppointmentAdminForm,
    ),
    Resource(
        slug="posts", model=Post, title="Journal (blog)", singular="article", icon="fa-newspaper",
        fields=["title", "slug", "excerpt", "body", "image", "is_published", "published_at"],
        columns=_list(("image", ""), ("title", "Title"), ("published_at", "Date"), ("is_published", "Published")),
        search=["title", "body"], filters=["is_published"], toggles=["is_published"], ordering=("-published_at",),
        public_url=lambda o: o.get_absolute_url(),
    ),
    Resource(
        slug="sections", model=ContentCard, title="Homepage cards", singular="homepage card", icon="fa-table-cells-large",
        fields=["section", "title", "text", "image", "image_file", "icon", "button_text", "url", "sort_order", "is_active"],
        columns=_list(("image", ""), ("title", "Title"), ("section", "Section"), ("url", "Link"), ("sort_order", "Order"), ("is_active", "Active")),
        search=["title", "text"], filters=["section", "is_active"], toggles=["is_active"], ordering=("section", "sort_order"),
        intro="Cards inside homepage sections: feature icons, three ways to begin, what we make, ring styles, promo banners and making-path steps. "
              "Saving here is live at once; “Homepage management” shows a preview first.",
    ),
    Resource(
        slug="home-products", model=HomeProductCard, title="Homepage product cards", singular="homepage product card",
        icon="fa-gem",
        fields=["section", "home_section", "product", "image", "image_file", "text", "swatch_colours", "sort_order", "is_active"],
        columns=_list(("image", ""), ("product", "Product"), ("section", "Original row"), ("home_section", "Your section"), ("sort_order", "Order"), ("is_active", "Active")),
        search=["product__name", "text"], filters=["section", "is_active"], toggles=["is_active"],
        ordering=("section", "sort_order"), select_related=("product", "home_section"),
        intro="The product cards of all homepage product sections. Easier: choose, order and preview them per section in "
              "Homepage management; here you give one card its own photo, text or colour dots. Each card opens "
              "its product; several cards can show the same product with different photos, as on your original homepage. "
              "A row without cards shows the products ticked “Featured” / “New arrival”.",
        public_url=lambda o: o.product.get_absolute_url(),
    ),
    Resource(
        slug="links", model=NavLink, title="Menus & footer links", singular="link", icon="fa-link",
        fields=["location", "label", "url", "open_in_new_tab", "sort_order", "is_active"],
        columns=_list(("label", "Label"), ("location", "Where"), ("url", "URL"), ("sort_order", "Order"), ("is_active", "Active")),
        search=["label", "url"], filters=["location", "is_active"], toggles=["is_active"], ordering=("location", "sort_order"),
        intro="Header navigation and the footer link columns. Column titles are in Site settings. What opens under a header "
              "link is in Mega menu.",
        form_class=NavLinkForm,
    ),
    Resource(
        slug="faqs", model=FAQ, title="FAQs", singular="FAQ", icon="fa-circle-question",
        fields=["group", "question", "answer", "sort_order", "is_active"],
        columns=_list(("question", "Question"), ("group", "Group"), ("sort_order", "Order"), ("is_active", "Active")),
        search=["question", "answer"], filters=["group", "is_active"], toggles=["is_active"], ordering=("group", "sort_order"),
        intro="Shown in the “Questions, answered” section of the homepage (three columns) and on the FAQ page (/faqs/).",
    ),
    Resource(
        slug="payment-icons", model=PaymentIcon, title="Payment icons", singular="payment icon", icon="fa-credit-card",
        fields=["name", "image", "image_file", "sort_order", "is_active"],
        columns=_list(("image", ""), ("name", "Name"), ("sort_order", "Order"), ("is_active", "Active")),
        search=["name"], toggles=["is_active"], ordering=("sort_order",),
        intro="Card / wallet logos shown at the bottom of the footer.",
    ),
]

REGISTRY = {r.slug: r for r in RESOURCES}
