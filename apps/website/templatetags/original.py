"""{% load original %} — helpers for the original website markup."""
from django import template

register = template.Library()

# A transparent 1×1 picture: an image whose file isn't in static/images/ yet keeps its size and place,
# without a "broken image" icon. It is replaced automatically once the file is copied there.
BLANK = "data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw=="


@register.filter
def src(image):
    """URL of an uploaded/attached image, or the transparent placeholder."""
    try:
        return image.url if image else BLANK
    except ValueError:
        return BLANK
