import hashlib

from django.conf import settings
from django.contrib import messages
from django.core.mail import mail_admins, send_mail
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.generic import TemplateView

from apps.customers.throttle import client_ip
from apps.dashboard.owner import can_use_admin
from apps.dashboard.permissions import has

from .forms import ContactForm
from .homepage.rendering import prepare
from .models import (
    FAQ, ContactMessage, HomePage, HomeSection, Page, SiteSettings,
)
from .product_rows import fill_product_sections


def faq_groups():
    groups = []
    for key, title in FAQ.Group.choices:
        items = list(FAQ.objects.filter(is_active=True, group=key))
        if items:
            groups.append({"key": key, "title": title, "items": items})
    return groups


def home_context(user, sections, home=None, editing=False):
    """Everything the homepage templates need for these sections. Also used by the previews of the homepage editor
    (`editing`: every part can be recognised by the editor)."""
    home = home or HomePage.load()
    return {
        "homepage_css": prepare(sections, home, marked=editing),
        "editing": editing,
        "sections": sections,
        "home": home,
        "card_media": fill_product_sections(sections, home),  # and section.row = its product cards
        "wishlist_ids": set(user.wishlist.values_list("product_id", flat=True)) if user.is_authenticated else set(),
    }


class HomeView(TemplateView):
    template_name = "frontend/home.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        HomeSection.ensure_builtins()
        sections = list(HomeSection.objects.filter(is_visible=True, is_draft=False).select_related("category")
                        .prefetch_related("images"))
        ctx.update(home_context(self.request.user, sections))
        return ctx


def page_view(request, slug):
    """Text pages (About, Privacy, Terms …). Drafts are visible only to signed-in staff (for previewing)."""
    page = get_object_or_404(Page.objects.prefetch_related("content_blocks"), slug=slug)
    if not page.is_published and not (can_use_admin(request.user) and has(request.user, "website.view_page")):
        # A draft that the menus link to (e.g. Privacy Policy before you've written it): show a short notice
        # instead of an error page. Nothing of the draft text is shown.
        return render(request, "frontend/page_draft.html", {"page": page}, status=200)
    return render(request, "frontend/page.html", {"page": page, "css_page": page})


def about_view(request):
    return page_view(request, "about")


def faq_view(request):
    return render(request, "frontend/faq.html", {"faq_groups": faq_groups()})


def _fingerprint(request):
    """The visitor's own connection, not the hosting proxy that every visitor comes through."""
    return hashlib.sha256(f"{settings.SECRET_KEY}:{client_ip(request)}".encode()).hexdigest()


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
