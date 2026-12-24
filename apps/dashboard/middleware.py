"""One lock in front of the whole admin area: every address under /dashboard/ and /django-admin/ (pages, forms, JSON,
sign-in forms, unknown addresses) answers 403 unless the visitor is signed in and `owner.can_use_admin` says yes.

There is no separate admin sign-in form. The owner signs in on the normal customer sign-in page, which says nothing
about an admin area, and is then taken to the dashboard. The views keep their own checks behind this one."""
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils.cache import add_never_cache_headers
from django.views.defaults import permission_denied

from .owner import can_use_admin


class AdminAreaMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        areas = (reverse("dashboard:home"), reverse("admin:index"))
        if request.path.startswith(areas) and not can_use_admin(request.user):
            response = permission_denied(request, PermissionDenied())
            add_never_cache_headers(response)
            return response
        return self.get_response(request)
