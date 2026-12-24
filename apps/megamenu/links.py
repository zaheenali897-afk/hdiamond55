"""Which addresses a menu link may open. Used when saving (validator) and again when showing a link."""
import re

from django.core.exceptions import ValidationError

_SAFE = re.compile(r"^(/(?![/\\])|#|\?|https?://[^\s/]|mailto:|tel:)", re.IGNORECASE)


def is_safe_url(url):
    """This website (/…, #…, ?…), http(s), e-mail and phone links. Never javascript:, data: or //other-site."""
    url = url or ""
    return bool(_SAFE.match(url)) and not re.search(r"[\x00-\x20\x7f\\]", url)


def validate_menu_url(url):
    if not is_safe_url(url):
        raise ValidationError("Use an address on this website (e.g. /shop/ or /contact/), or one starting with "
                              "https://, mailto: or tel:. Spaces are not allowed.")
