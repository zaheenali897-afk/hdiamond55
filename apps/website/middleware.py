from django.conf import settings
from django.template.loader import render_to_string
from django.utils.functional import cached_property

from apps.payments import gateways

from . import image_sync


class OriginalImagesMiddleware:
    """Before a website page is built, add pictures newly copied to static/images/ to their original places
    (see image_sync.py). Only a quick folder check unless the folder changed."""

    SKIP = ("/static/", "/media/", "/dashboard/", "/django-admin/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "GET" and not request.path.startswith(self.SKIP):
            image_sync.sync_if_changed()
        return self.get_response(request)


class ContentSecurityPolicyMiddleware:
    """Tells the browser where scripts, styles and pictures may come from. Report only: the browser writes what doesn't
    fit to its console and blocks nothing."""

    def __init__(self, get_response):
        self.get_response = get_response

    @cached_property
    def policy(self):
        """The last rule is form-action: the pages of the payment providers are added to it."""
        return " ".join([settings.CSP_REPORT_ONLY, *dict.fromkeys(host for gateway in gateways.every() for host in gateway.hosts)])

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy-Report-Only", self.policy)
        return response


class MethodNotAllowedPageMiddleware:
    """Opening an address that only takes forms (405) is an empty page in Django. A person in a browser gets the error page."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if response.status_code == 405 and not response.streaming and not response.content and "text/html" in request.headers.get("Accept", ""):
            response.content = render_to_string("405.html")
        return response
