"""Changing the email address of a customer (or limited staff) account. The owner's address has its own steps in the
dashboard (apps/dashboard/owner.py).

1. My details: new address + current password. Nothing changes yet; the new address gets a link.
2. The link, opened while signed in to the same account, shows a button that makes the change.
3. The old address gets a notice.

The link is signed, not stored. It ends after an hour, after one use, and when the password changes. It needs the sign-in
as well: with a typing mistake the link reaches a stranger, who can do nothing with it."""
from django.contrib.auth import get_user_model
from django.core import signing
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.urls import reverse
from django.utils.crypto import constant_time_compare, salted_hmac

SALT = "customers.email-change"
LIFETIME = 60 * 60


def is_taken(user, email):
    return get_user_model().objects.exclude(pk=user.pk).filter(Q(email__iexact=email) | Q(username__iexact=email)).exists()


def _mark(user):
    return salted_hmac(SALT, user.password, algorithm="sha256").hexdigest()[:20]


def send_link(request, email):
    from apps.website.emails import send_email
    user = request.user
    token = signing.dumps({"user": user.pk, "old": user.email, "new": email, "mark": _mark(user)}, salt=SALT)
    link = request.build_absolute_uri(reverse("customers:email_confirm", args=[token]))
    return send_email("Confirm your new email address", (
        f"Hello {user.first_name or 'there'},\n\nTo use this address for your H Diamond Jewellery account, sign in and open this "
        f"link:\n\n{link}\n\nIt works for one hour. If you didn't ask for this, ignore this email: nothing changes."), email)


def read_link(user, token):
    """The new address, or None when the link is wrong, old, used or meant for another account."""
    try:
        data = signing.loads(token, salt=SALT, max_age=LIFETIME)
    except signing.BadSignature:
        return None
    if data["user"] != user.pk or data["old"] != user.email or not constant_time_compare(data["mark"], _mark(user)):
        return None
    return data["new"]


def complete(user, token):
    """Returns the new address, or None when nothing was changed."""
    from apps.dashboard.owner import current_owner
    from apps.website.emails import send_email
    try:
        with transaction.atomic():
            user = get_user_model().objects.select_for_update().get(pk=user.pk)
            email, old, owner = read_link(user, token), user.email, current_owner()
            if not email or is_taken(user, email) or user.is_superuser or (owner and owner.user_id == user.pk):
                return None
            if "@" in user.username:
                user.username = email  # these accounts sign in with their email
            user.email = email
            user.save(update_fields=["email", "username"])
    except IntegrityError:  # somebody registered with this address at this very moment
        return None
    if old:
        name, _, domain = email.partition("@")
        send_email("Your email address was changed", (
            f"The email address of your H Diamond Jewellery account was changed to {name[:1]}***@{domain}.\n\n"
            "If this wasn't you, please contact us straight away."), old)
    return email
