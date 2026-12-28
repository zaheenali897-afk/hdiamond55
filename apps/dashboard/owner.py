"""
The owner: the one account with full admin rights, and the only way to change its email address.

Every check of "is this an admin?" goes through `can_use_admin`:
- a superuser counts only when it is the account AND the email address stored in OwnerAccount;
- staff accounts are refused too, unless the owner switches them on (Owner email settings); then they keep the
  limited access their permissions give them;
- until an owner is recorded (a new website, or several superusers), staff and superusers work as before.

Changing the address: password -> code sent to the NEW address -> correct code -> password again -> changed.
Nothing about the account changes before the last step. Codes are stored only as a keyed hash and never logged.
"""
import secrets
from datetime import timedelta

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from .models import OwnerAccount, OwnerEmailChange

CODE_LIFETIME = timedelta(minutes=10)
CONFIRM_LIFETIME = timedelta(minutes=15)  # after the correct code, time to press the last button
RESEND_AFTER = timedelta(seconds=60)
MAX_ATTEMPTS = 5  # wrong codes, per code
MAX_CODES_PER_HOUR = 5


class OwnerEmailError(Exception):
    """A message that can be shown to the owner."""


# ---- who is an admin -------------------------------------------------------------------------------------------
def current_owner():
    return OwnerAccount.objects.select_related("user").filter(pk=1).first()


def is_owner(user, owner=None):
    owner = owner or current_owner()
    return bool(owner and user.is_active and user.is_staff and user.is_superuser and user.pk == owner.user_id
                and user.email.lower() == owner.email.lower())


def can_use_admin(user):
    if not (user.is_authenticated and user.is_active and user.is_staff):
        return False
    owner = current_owner()
    if owner is None:  # nobody recorded yet: only a full admin, never a limited staff account
        return user.is_superuser
    return is_owner(user, owner) or (owner.staff_allowed and not user.is_superuser)


def can_change_owner_email(user):
    """The owner; or, while no owner is recorded, a superuser (who becomes the owner by finishing the steps)."""
    return user.is_authenticated and user.is_superuser and can_use_admin(user)


# ---- the steps -------------------------------------------------------------------------------------------------
def email_can_be_sent():
    """Never "send" a code to a log or a file on the live website."""
    unreal = ("console", "dummy", "filebased")
    return settings.DEBUG or settings.EMAIL_BACKEND.split(".")[-2] not in unreal


def clean_new_email(user, value):
    try:
        email = forms.EmailField(max_length=150).clean((value or "").strip()).lower()  # 150: also the username
    except forms.ValidationError as error:
        raise OwnerEmailError(" ".join(error.messages)) from None
    owner = current_owner()
    if owner and owner.verified_at and email == owner.email.lower():
        raise OwnerEmailError("This is already the authorised address.")
    _check_free(user, email)
    return email


def _check_free(user, email):
    if get_user_model().objects.exclude(pk=user.pk).filter(Q(email__iexact=email) | Q(username__iexact=email)).exists():
        raise OwnerEmailError("Another account already uses this address. Choose a different one.")


def _hash(change, user, code):
    # The password hash is part of it: a changed password makes waiting codes useless.
    return salted_hmac("dashboard.owner-email", f"{change.pk}|{change.new_email}|{user.password}|{code}",
                       algorithm="sha256").hexdigest()


def pending_change(user):
    return OwnerEmailChange.objects.filter(user=user, closed_at=None, expires_at__gt=timezone.now()).first()


def _lock(user):
    """One step at a time per account."""
    return get_user_model().objects.select_for_update().get(pk=user.pk)


def send_code(user, email):
    from apps.website.emails import send_email
    if not email_can_be_sent():
        raise OwnerEmailError("Email sending isn't set up on this website, so a code can't be sent.")
    now = timezone.now()
    with transaction.atomic():
        user = _lock(user)
        _check_free(user, email)
        sent = OwnerEmailChange.objects.filter(user=user, created_at__gt=now - timedelta(hours=1))
        latest = sent.first()
        if latest and latest.created_at > now - RESEND_AFTER:
            raise OwnerEmailError("A code was sent a moment ago. Please wait a minute before asking for another.")
        if sent.count() >= MAX_CODES_PER_HOUR:
            raise OwnerEmailError("Too many codes were requested. Please try again in an hour.")
        OwnerEmailChange.objects.filter(user=user, closed_at=None).update(closed_at=now)
        change = OwnerEmailChange.objects.create(user=user, old_email=user.email, new_email=email,
                                                 expires_at=now + CODE_LIFETIME)
        code = f"{secrets.randbelow(10 ** 6):06d}"
        change.code_hash = _hash(change, user, code)
        change.save(update_fields=["code_hash"])
    minutes = int(CODE_LIFETIME.total_seconds() // 60)
    if not send_email("Your verification code", (
            f"Your verification code is {code}\n\nIt works for {minutes} minutes. It confirms this address as the owner "
            "email of the H Diamond website.\n\nIf you didn't ask for this, ignore this email and don't share the code."), email):
        OwnerEmailChange.objects.filter(pk=change.pk).update(closed_at=timezone.now())
        raise OwnerEmailError("The email could not be sent. Nothing was changed; please try again later.")
    return change


def verify_code(user, code):
    code = "".join((code or "").split())
    with transaction.atomic():
        user = _lock(user)
        change = pending_change(user)
        if change is None:
            error = "This code has expired. Please ask for a new one."
        elif change.verified_at:
            return change
        elif constant_time_compare(change.code_hash, _hash(change, user, code)):
            change.verified_at = timezone.now()
            change.expires_at = change.verified_at + CONFIRM_LIFETIME
            change.save(update_fields=["verified_at", "expires_at"])
            return change
        else:
            change.attempts += 1
            left = MAX_ATTEMPTS - change.attempts
            if left <= 0:
                change.closed_at = timezone.now()
            change.save(update_fields=["attempts", "closed_at"])
            error = (f"That code is not correct. {left} attempt{'s' if left != 1 else ''} left." if left > 0 else
                     "Too many wrong codes. This code no longer works; please ask for a new one.")
    raise OwnerEmailError(error)  # outside the transaction, so the wrong attempt stays counted


def cancel_change(user):
    OwnerEmailChange.objects.filter(user=user, closed_at=None).update(closed_at=timezone.now())


def complete_change(user, password):
    """The only place where the owner's address changes. `password` (already checked) is stored again with a new salt:
    that signs the account out on every device and cancels every password-reset link sent before."""
    now = timezone.now()
    try:
        with transaction.atomic():
            user = _lock(user)
            change = pending_change(user)
            if change is None or not change.verified_at:
                raise OwnerEmailError("Verify the new address first; the earlier code has expired.")
            _check_free(user, change.new_email)
            user.email = user.username = change.new_email  # the dashboard signs in with the username
            user.set_password(password)
            user.save(update_fields=["email", "username", "password"])
            owner = current_owner()
            if change.old_email.lower() != change.new_email:
                changed_at = now
            else:
                changed_at = owner.changed_at if owner else None
            OwnerAccount.objects.update_or_create(pk=1, defaults={
                "user": user, "email": change.new_email, "verified_at": change.verified_at, "changed_at": changed_at})
            change.closed_at = change.completed_at = now
            change.save(update_fields=["closed_at", "completed_at"])
    except IntegrityError:  # somebody registered with this address at this very moment
        raise OwnerEmailError("Another account already uses this address. Nothing was changed.") from None
    return change


def notify_old_address(change):
    """True: sent. None: nothing to send. The new address is not named in full."""
    from apps.website.emails import send_email
    if not change.old_email or change.old_email.lower() == change.new_email:
        return None
    name, _, domain = change.new_email.partition("@")
    return send_email("The owner email of your website was changed", (
        f"The owner email of the H Diamond website was changed on {timezone.localtime(change.completed_at):%d %B %Y at %H:%M} "
        f"to {name[:1]}***@{domain}.\n\nThis address can no longer be used to sign in as the owner. The account was signed out "
        "everywhere.\n\nIf this wasn't you, contact the person who manages your website hosting straight away and ask for the "
        "“Owner email recovery” steps in DEPLOYMENT_GUIDE.md."), change.old_email)
