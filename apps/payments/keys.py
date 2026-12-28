"""Provider keys are kept encrypted in the database, so a database copy or backup alone doesn't reveal them. The key for
that comes from DJANGO_SECRET_KEY: when that changes, the provider keys have to be entered again (until then the provider
is not offered)."""
import base64
import json

from cryptography.fernet import Fernet, InvalidToken
from django.utils.crypto import salted_hmac


def _box():
    return Fernet(base64.urlsafe_b64encode(salted_hmac("payments.keys", "v1", algorithm="sha256").digest()))


def lock(values):
    return _box().encrypt(json.dumps(values).encode()).decode() if values else ""


def unlock(text):
    """The saved values, or None when they can't be read any more."""
    if not text:
        return {}
    try:
        return json.loads(_box().decrypt(text.encode()))
    except (InvalidToken, ValueError):
        return None
