from django.db.models import Q
import hashlib

from django.conf import settings
from django.contrib import messages
from django.core.mail import mail_admins, send_mail
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.generic import TemplateView

from apps.products.models import Category, Product, Review
from apps.products.shapes import shape_values

from .forms import ContactForm
from .models import (
    FAQ, ContactMessage, ContentCard, HomePage, HomeProductCard, HomeSection, Page, SiteSettings, SystemPage,
)


PREFETCH = ("metal_colours", "images__metal_colour", "ring_sizes", "stone_options",
            "variations__attribute_values__attribute", "variations__gallery_images")


def card_data(product, picture=None, text="", colour_order=""):
    """Everything a homepage product card shows, read from the Product itself (one product database)."""
    from apps.products.media import colour_options, product_media

    options = colour_options(product)
    names = [n.strip().lower() for n in colour_order.split(",") if n.strip()]
    if names:  # the card's own dot order (e.g. gold, silver, rose as in the original HTML)
        by_name = {o["name"].lower(): o for o in options}
        options = [by_name[n] for n in names if n in by_name]
    # Quick add works for simple products with nothing to choose except the colour (which uses the first dot).
    needs_choice = product.is_variable or product.ring_sizes.exists() or product.stone_options.exists()
    colours = [c for c in product.metal_colours.all() if c.is_active]
    first_colour = product.default_colour if product.default_colour in colours else (colours[0] if colours else None)
    return {
        "product": product,
        "picture": picture or product.display_image,
        "text": text or product.short_description or product.name,
        "options": options,
        "thumbs": product_media(product)["default"][:4],
        "quick_add": not needs_choice and product.in_stock,
        "quick_colour": first_colour.pk if first_colour else "",
    }


def home_product_cards(section, fallback, limit=4, category=None):
    """The product cards of a homepage row: the cards set in Dashboard › Homepage product cards; when the row has
    none, products of the chosen category, otherwise the products ticked Featured / New arrival."""
    limit = limit or 4
    cards = list(HomeProductCard.objects.filter(section=section, is_active=True, product__is_active=True)
                 .select_related("product").prefetch_related(*("product__" + p for p in PREFETCH))[:limit])
    if cards:
        return [card_data(c.product, c.image or None, c.text, c.swatch_colours) for c in cards]
    if category is not None:
        fallback = Product.objects.active().filter(Q(category=category) | Q(category__parent=category))
    return [card_data(p) for p in fallback.prefetch_related(*PREFETCH)[:limit]]


def faq_groups():
    groups = []
    for key, title in FAQ.Group.choices:
        items = list(FAQ.objects.filter(is_active=True, group=key))
        if items:
            groups.append({"key": key, "title": title, "items": items})
    return groups


class HomeView(TemplateView):
    template_name = "frontend/home.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        HomeSection.ensure_builtins()
        sections = list(HomeSection.objects.filter(is_visible=True).prefetch_related("images"))
        kinds = {s.kind for s in sections}
        cards = {}
        for card in ContentCard.objects.filter(is_active=True):
            cards.setdefault(card.section, []).append(card)
        products = Product.objects.active()
        home = HomePage.load()
        ctx.update(
            sections=sections,
            home=home,
            cards=cards,
            shapes=shape_values() if "shapes" in kinds else [],
            favourite_cards=home_product_cards("favourites", products.filter(is_featured=True), home.favourites_limit,
                                               home.favourites_category) if "favourites" in kinds else [],
            new_cards=home_product_cards("new", products.filter(is_new_arrival=True), home.new_limit,
                                         home.new_category) if "new" in kinds else [],
            wishlist_ids=set(self.request.user.wishlist.values_list("product_id", flat=True))
            if self.request.user.is_authenticated else set(),
            faq_groups=faq_groups() if "faq" in kinds else [],
            home_categories=Category.objects.filter(is_active=True, parent__isnull=True)[:6] if "categories" in kinds else [],
            testimonials=(Review.objects.approved().select_related("product", "user").order_by("-review_date", "-created_at")[:3]
                          if "testimonials" in kinds else []),
        )
        return ctx


def page_view(request, slug):
    """Text pages (About, Privacy, Terms …). Drafts are visible only to signed-in staff (for previewing)."""
    page = get_object_or_404(Page.objects.prefetch_related("content_blocks"), slug=slug)
    if not page.is_published and not request.user.is_staff:
        # A draft that the menus link to (e.g. Privacy Policy before you've written it): show a short notice
        # instead of an error page. Nothing of the draft text is shown.
        return render(request, "frontend/page_draft.html", {"page": page}, status=200)
    return render(request, "frontend/page.html", {"page": page, "css_page": page})


def about_view(request):
    return page_view(request, "about")


def faq_view(request):
    return render(request, "frontend/faq.html", {"faq_groups": faq_groups()})


def _fingerprint(request):
    ip = request.META.get("REMOTE_ADDR", "")
    return hashlib.sha256(f"{settings.SECRET_KEY}:{ip}".encode()).hexdigest()


CONTACT_LIMIT_PER_HOUR = 5


def contact_view(request):
    form = ContactForm(request.POST or None)
    if request.method == "POST":
        fingerprint = _fingerprint(request)
        recent = ContactMessage.objects.filter(ip_hash=fingerprint,
                                               created_at__gte=timezone.now() - timezone.timedelta(hours=1)).count()
        if recent >= CONTACT_LIMIT_PER_HOUR:
            messages.error(request, "You've sent several messages already. Please wait a while, or call us.")
        elif form.is_valid():
            msg = form.save(commit=False)
            msg.ip_hash = fingerprint
            msg.save()
            site = SiteSettings.load()
            body = (f"New message from the website contact form.\n\nName: {msg.name}\nEmail: {msg.email}\n"
                    f"Phone: {msg.phone or '-'}\nSubject: {msg.subject or '-'}\n\n{msg.message}\n")
            if site.email:
                send_mail(f"Website message: {msg.subject or msg.name}", body, None, [site.email], fail_silently=True)
            else:
                mail_admins("Website message", body, fail_silently=True)
            messages.success(request, "Thank you — your message has been sent. We'll reply as soon as we can.")
            return redirect("contact")
    return render(request, "frontend/contact.html", {"form": form})
