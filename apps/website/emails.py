"""Transactional emails (orders, appointments), sent with the site's normal Django email settings (EMAIL_*).

A failed email never breaks an order or a booking: the problem is written to the log instead (without the
customer's address or any mail-server password)."""
import logging

from django.core.mail import EmailMessage, get_connection

from .models import SiteSettings

log = logging.getLogger(__name__)
TIMEOUT = 5  # seconds: an unreachable mail server must not keep a customer waiting


def send_email(subject, body, to, reply_to=None):
    """Returns True when the mail server accepted the message."""
    try:
        EmailMessage(" ".join(subject.split()), body, None, [to], reply_to=[reply_to] if reply_to else None,
                     connection=get_connection(timeout=TIMEOUT)).send()
        return True
    except Exception as exc:  # noqa: BLE001 - any mail problem is logged, never shown to the customer
        log.error("Email “%s” was not sent (%s). Check the EMAIL_* settings.", subject, type(exc).__name__)
        return False


def send_staff_email(subject, body, reply_to=None):
    """To the email address in Dashboard › Site settings › Contact details (never a guessed address)."""
    address = (SiteSettings.load().email or "").strip()
    if not address:
        log.warning("Staff email “%s” was not sent: no email address in Dashboard › Site settings.", subject)
        return False
    return send_email(subject, body, address, reply_to)
