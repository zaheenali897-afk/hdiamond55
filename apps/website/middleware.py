from django.conf import settings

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
