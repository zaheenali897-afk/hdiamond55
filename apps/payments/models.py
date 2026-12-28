"""Payment providers and currencies, managed in Dashboard › Payments. No key is ever shown again after saving."""
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone

from apps.orders.models import NO_CENTS

from . import keys
from .countries import NAMES

BASE = "GBP"  # the currency of all prices and orders
NOT_SUPPORTED = frozenset("BHD IQD JOD KWD LYD OMR TND".split())  # three decimals: every provider rounds them differently


class Currency(models.Model):
    class Source(models.TextChoices):
        AUTO = "auto", "Automatic (daily)"
        MANUAL = "manual", "I set the rate myself"

    LIFETIME = {"auto": timedelta(hours=96), "manual": timedelta(days=30)}  # older rates are not used

    code = models.CharField(max_length=3, unique=True, validators=[RegexValidator(r"^[A-Z]{3}\Z", "Three capital letters, e.g. USD.")])
    name = models.CharField(max_length=60)
    symbol = models.CharField(max_length=6, blank=True)
    decimals = models.PositiveSmallIntegerField(default=2, editable=False)
    source = models.CharField("Exchange rate", max_length=10, choices=Source.choices, default=Source.AUTO)
    rate = models.DecimalField("1 GBP =", max_digits=18, decimal_places=6, null=True, blank=True, validators=[MinValueValidator(Decimal("0.000001"))])
    rate_from = models.CharField(max_length=80, blank=True, editable=False)
    rate_at = models.DateTimeField(null=True, blank=True, editable=False)
    rate_tried_at = models.DateTimeField(null=True, blank=True, editable=False)
    is_active = models.BooleanField("Offer at checkout", default=False)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "code"]
        verbose_name_plural = "currencies"

    def __str__(self):
        return f"{self.code} — {self.name}"

    def clean(self):
        if self.code in NOT_SUPPORTED:
            raise ValidationError({"code": "This currency has three decimals, which isn't supported."})
        if self.source == self.Source.MANUAL and self.code != BASE and not self.rate:
            raise ValidationError({"rate": "Enter how much 1 GBP is in this currency."})

    def save(self, *args, **kwargs):
        self.decimals = 0 if self.code in NO_CENTS else 2
        if self.code == BASE:
            self.rate, self.is_active = Decimal(1), True
        elif self.source == self.Source.MANUAL and kwargs.get("update_fields") is None:
            before = Currency.objects.filter(pk=self.pk).first() if self.pk else None
            if before is None or before.source != self.source or before.rate != self.rate:
                self.rate_at, self.rate_from = timezone.now(), "Set by you"
        super().save(*args, **kwargs)

    @property
    def is_base(self):
        return self.code == BASE

    @property
    def is_fresh(self):
        return self.is_base or bool(self.rate and self.rate_at and timezone.now() - self.rate_at < self.LIFETIME[self.source])

    @property
    def rate_plain(self):
        return f"{self.rate.normalize():f}" if self.rate else ""

    @property
    def rate_text(self):
        if self.is_base:
            return "Prices are in pounds"
        if not self.rate:
            return "No rate yet"
        return f"{self.rate_plain} · {self.rate_from} · {timezone.localtime(self.rate_at):%-d %b %Y}{'' if self.is_fresh else ' · TOO OLD, not offered'}"

    def convert(self, pounds):
        """The amount the customer is charged."""
        return (pounds * (self.rate if not self.is_base else 1)).quantize(Decimal(1).scaleb(-self.decimals), ROUND_HALF_UP)

    def text(self, amount):
        amount = f"{self.symbol}{amount:,.{self.decimals}f}"
        return amount if self.is_base else f"{amount} {self.code}"


class PaymentProvider(models.Model):
    """One way to pay: a merchant account at a provider, or an offline method such as cash on delivery."""

    class Reach(models.TextChoices):
        ALL = "all", "All countries the provider allows"
        ONLY = "only", "Only the countries below"
        EXCEPT = "except", "All except the countries below"

    code = models.SlugField(max_length=30, unique=True, editable=False)
    adapter = models.CharField("Provider", max_length=30, editable=False)
    name = models.CharField("Name customers see", max_length=60)
    description = models.CharField("Short text for customers", max_length=250, blank=True)
    is_enabled = models.BooleanField("Offer at checkout", default=False)
    is_live = models.BooleanField("Live mode (real money)", default=False)
    merchant_country = models.CharField("Country your merchant account is registered in", max_length=2, blank=True)
    methods = models.JSONField("Ways to pay", default=list, blank=True)
    currencies = models.JSONField("Currencies your account may charge", default=list, blank=True)
    reach = models.CharField("Customers in", max_length=10, choices=Reach.choices, default=Reach.ALL)
    countries = models.JSONField(default=list, blank=True)
    min_total = models.DecimalField("Only for orders from (£)", max_digits=12, decimal_places=2, null=True, blank=True)
    max_total = models.DecimalField("Only for orders up to (£)", max_digits=12, decimal_places=2, null=True, blank=True)
    confirmed = models.BooleanField(
        "My merchant account is approved for these countries, currencies and ways to pay", default=False,
        help_text="Check it in your account at the provider. Needed for live mode.")
    sort_order = models.PositiveIntegerField(default=0)
    locked_keys = models.TextField(blank=True, editable=False)
    tested_at = models.DateTimeField(null=True, blank=True, editable=False)
    facts = models.JSONField(default=dict, blank=True, editable=False)  # what the provider itself told us in the test
    trial_at = models.DateTimeField(null=True, blank=True, editable=False)  # first finished payment in test mode
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.code:
            n, self.code = 1, self.adapter
            while PaymentProvider.objects.filter(code=self.code).exists():
                n += 1
                self.code = f"{self.adapter}-{n}"
        super().save(*args, **kwargs)

    @property
    def gateway(self):
        from .gateways import get

        return get(self.adapter)

    @property
    def keys(self):
        return keys.unlock(self.locked_keys) or {}

    def set_keys(self, values):
        self.locked_keys = keys.lock(values)

    @property
    def is_online(self):
        return bool(self.gateway and self.gateway.online)

    @property
    def problems(self):
        """Why this provider can't be offered, in the owner's words. Empty = ready."""
        gateway, found = self.gateway, []
        if gateway is None:
            return ["This provider is not part of the website any more."]
        if self.locked_keys and keys.unlock(self.locked_keys) is None:
            found.append("The saved keys can't be read any more (the website's secret key changed). Enter them again.")
        elif missing := [k.label for k in gateway.keys if k.required and not self.keys.get(k.name)]:
            found.append(f"Still missing: {', '.join(missing)}.")
        if gateway.online:
            if not self.merchant_country:
                found.append("Choose the country your merchant account is registered in.")
            elif not gateway.takes_merchant(self.merchant_country):
                found.append(f"{gateway.label} doesn't open merchant accounts in {NAMES.get(self.merchant_country, self.merchant_country)}.")
            if gateway.methods and not self.active_methods:
                found.append("Choose at least one way to pay.")
            if not found and not self.tested_at:
                found.append("Press “Test connection” first.")
            if self.is_live and not self.confirmed:
                found.append("Confirm that your merchant account is approved (the tick box).")
            if self.is_live and gateway.needs_trial and not self.trial_at:
                found.append("Switch live mode off and finish one test payment on your website first.")
        if not self.charges:
            found.append("Choose at least one currency.")
        return found

    @property
    def charges(self):
        """Currency codes this account may charge: the provider's, the account's and the owner's choice together."""
        gateway = self.gateway
        if gateway is None:
            return set()
        chosen = set(gateway.currencies) if gateway.currencies and len(gateway.currencies) == 1 else set(self.currencies)
        return {c for c in chosen if gateway.takes_currency(c, self.merchant_country) and c in self.facts.get("currencies", chosen)}

    def delivers_to(self, code):
        """Is this customer country allowed by the provider and by the owner's own list?"""
        listed = code in self.countries
        return self.gateway.takes_customer(code) and (
            self.reach == self.Reach.ALL or listed == (self.reach == self.Reach.ONLY))

    @property
    def active_methods(self):
        gateway = self.gateway
        return [m for m in gateway.methods if m.key in self.methods and m.open_to_merchant(self.merchant_country)] if gateway else []

    @property
    def state(self):
        """(text, badge colour) for the dashboard."""
        if self.problems:
            return "Not ready", "amber"
        if not self.is_enabled:
            return "Off", ""
        return ("On", "green") if self.is_live or not self.is_online else ("Test mode: only you see it", "blue")
