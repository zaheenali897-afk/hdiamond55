import re

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

from apps.customers.throttle import ThrottledAdminAuthenticationForm
from apps.dashboard.owner import can_use_admin
from apps.website.views import HomeView, about_view, contact_view, faq_view, page_view

admin.site.site_header = "H Diamond — Maintenance Admin"
admin.site.login_form = ThrottledAdminAuthenticationForm  # login rate limiting
admin.site.has_permission = lambda request: can_use_admin(request.user)  # same rule as the dashboard

urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("", include("apps.products.urls")),
    path("collection/", include("apps.megamenu.urls")),
    path("", include("apps.orders.urls")),
    path("", include("apps.payments.urls")),
    path("bag/", include("apps.cart.urls")),
    path("account/", include("apps.customers.urls")),
    path("wishlist/", include("apps.wishlist.urls")),
    path("book-appointment/", include("apps.appointments.urls")),
    path("journal/", include("apps.blog.urls")),
    path("page/<slug:slug>/", page_view, name="page"),
    path("about/", about_view, name="about"),
    path("faqs/", faq_view, name="faqs"),
    path("contact/", contact_view, name="contact"),
    path("dashboard/", include("apps.dashboard.urls")),
    path("django-admin/", admin.site.urls),  # Django's built-in admin, for superusers
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif settings.SERVE_MEDIA:
    # Local media on a permanent disk (Railway volume / Render disk) served by Django itself.
    urlpatterns += [re_path(r"^%s(?P<path>.*)$" % re.escape(settings.MEDIA_URL.lstrip("/")), serve,
                            {"document_root": settings.MEDIA_ROOT})]
