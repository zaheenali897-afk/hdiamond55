"""
Login rate limiting (the sign-in page, for customers and the owner; also Django admin's own form).

Counters live in the LoginThrottle table, so every server / Vercel instance shares them and clearing cookies or
switching browser does not reset them. They are completely separate from sessions and shopping bags.

Limits, per 15 minutes:
- LIMIT_ACCOUNT wrong passwords for one account from one internet connection
- LIMIT_CONNECTION wrong passwords in total from one internet connection
There is deliberately no limit per account across ALL connections: anyone could use it to lock the owner out.

An attempt is counted BEFORE the password is checked (and given back after a correct one), so many simultaneous
guesses can't slip past the limit.
"""
import ipaddress
import logging
from datetime import timedelta

from django import forms
from django.conf import settings
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth import get_user_model
from django.db import OperationalError, ProgrammingError, transaction
from django.db.models import Case, F, Value, When
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .models import LoginThrottle

log = logging.getLogger(__name__)

WINDOW = timedelta(minutes=15)
LIMIT_ACCOUNT = 5
LIMIT_CONNECTION = 20
BLOCKED_MESSAGE = "Too many sign-in attempts. Please wait 15 minutes and try again, or reset your password."


def client_ip(request):
    """The visitor's address, taken only from a header the visitor can't forge.

    Vercel overwrites X-Forwarded-For with the real client address. Other proxies (nginx, Render, Railway) append
    the address they saw, so only the LAST entry can be trusted there."""
    forwarded = [x.strip() for x in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if x.strip()]
    if forwarded and settings.IS_VERCEL:
        ip = forwarded[0]
    elif forwarded and getattr(settings, "SECURE_PROXY_SSL_HEADER", None):
        ip = forwarded[-1]
    else:
        ip = request.META.get("REMOTE_ADDR", "")
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if address.version == 6:
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        # One home/office gets a whole /64 of IPv6 addresses: count them as one connection.
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)


def _account(username):
    """One name per account, whether the customer typed the email or the username, in any letter case."""
    name = username.strip()
    users = get_user_model().objects
    user = users.filter(username__iexact=name).first() or users.filter(email__iexact=name).first()
    return f"user:{user.pk}" if user else f"name:{name.lower()}"


def _key(*parts):
    """One-way hash: the table never holds an email, username or IP address."""
    return salted_hmac("customers.login-throttle", "|".join(parts), algorithm="sha256").hexdigest()


def _keys(request, username):
    ip = client_ip(request)
    return _key("account", _account(username), ip), _key("connection", ip)


def _locked_row(key, now):
    while True:
        LoginThrottle.objects.get_or_create(key=key, defaults={"expires_at": now + WINDOW})
        row = LoginThrottle.objects.select_for_update().filter(key=key).first()
        if row:  # None: another server cleaned up this expired row in between
            return row


def reserve_attempt(request, username):
    """Count one attempt. Returns False when the limit is reached (the password must then not be checked)."""
    now = timezone.now()
    account_key, connection_key = _keys(request, username)
    with transaction.atomic():
        rows = []
        # Always locked in the same order, so two servers never wait for each other.
        for key, limit in sorted([(account_key, LIMIT_ACCOUNT), (connection_key, LIMIT_CONNECTION)]):
            row = _locked_row(key, now)
            if row.expires_at <= now:
                row.failures = 0
            if row.failures >= limit:
                return False
            rows.append(row)
        for row in rows:
            if row.failures == 0:
                row.expires_at = now + WINDOW  # the 15 minutes start at the first wrong password
            row.failures += 1
            row.save(update_fields=["failures", "expires_at"])
    return True


def release_attempt(request, username):
    """Correct password: forget this account's wrong attempts and give back this attempt for the connection."""
    account_key, connection_key = _keys(request, username)
    LoginThrottle.objects.filter(key=account_key).update(failures=0)
    LoginThrottle.objects.filter(key=connection_key).update(
        failures=Case(When(failures__gt=0, then=F("failures") - 1), default=Value(0)))
    remove_expired()


def within_limit(action, limit, window, *who):
    """Count one use of a public form (password reset, sign-up, booking, order …) by `who`: an internet connection or an
    email address. False when there were already `limit` within `window`. Same table, also without readable names."""
    now, key = timezone.now(), _key("form", action, *who)
    with transaction.atomic():
        row = _locked_row(key, now)
        if row.expires_at <= now:
            row.failures = 0
        if row.failures >= limit:
            return False
        if row.failures == 0:
            row.expires_at = now + window
        row.failures += 1
        row.save(update_fields=["failures", "expires_at"])
    remove_expired()
    return True


def form_allowed(request, action, per_connection, email="", per_email=0):
    """Limits per hour. `email`: whoever would get the mail this form sends."""
    hour = timedelta(hours=1)
    return within_limit(action, per_connection, hour, client_ip(request)) and (
        not email or within_limit(action, per_email, hour, "email", email.strip().lower()))


def remove_expired(batch=200):
    """Keep the table small. Only ever touches this table's own expired rows."""
    with transaction.atomic():
        old = list(LoginThrottle.objects.select_for_update(skip_locked=True)
                   .filter(expires_at__lt=timezone.now()).values_list("pk", flat=True)[:batch])
        LoginThrottle.objects.filter(pk__in=old).delete()


class ThrottledLoginMixin:
    """Put in front of any AuthenticationForm."""

    def clean(self):
        username = self.cleaned_data.get("username")
        if not username or not self.cleaned_data.get("password"):
            return super().clean()
        counting = True
        try:
            allowed = reserve_attempt(self.request, username)
        except (ProgrammingError, OperationalError):
            # The table doesn't exist yet (migration customers 0002 not applied): sign-in keeps working as before.
            log.exception("Login rate limiting is NOT active (is the migration customers.0002_loginthrottle applied?)")
            allowed, counting = True, False
        if not allowed:
            raise forms.ValidationError(BLOCKED_MESSAGE, code="throttled")
        users = get_user_model().objects
        if not users.filter(username=username).exists():  # the email address, or another letter case
            match = users.filter(username__iexact=username.strip()).first() or \
                users.filter(email__iexact=username.strip()).first()
            if match:
                self.cleaned_data["username"] = match.username
        cleaned = super().clean()  # raises when the password is wrong: the attempt stays counted
        if counting:
            release_attempt(self.request, username)
        return cleaned


class ThrottledAdminAuthenticationForm(ThrottledLoginMixin, AdminAuthenticationForm):
    """/django-admin/ sign-in."""
