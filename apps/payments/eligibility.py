"""Which ways to pay a customer may see. Every rule is checked separately, and again when the order is sent:

1. the owner switched the provider on, and it is ready (keys, tested, approved, merchant country allowed);
2. the provider and the owner allow the delivery country and the billing country;
3. the provider, the merchant account and the owner allow the currency, and it has a recent exchange rate;
4. the order total is within the owner's limits;
5. at least one way to pay (Visa, Apple Pay...) works for that merchant country, billing country and currency."""
from dataclasses import dataclass
from decimal import Decimal

from . import rates
from .countries import code_for
from .models import BASE, Currency, PaymentProvider


@dataclass(frozen=True)
class Offer:
    provider: PaymentProvider
    currency: Currency
    amount: Decimal  # what the customer pays, in `currency`
    methods: tuple

    @property
    def code(self):
        return self.provider.code


def is_tester(user):
    """Providers in test mode are only shown to the signed-in owner."""
    from apps.dashboard.owner import can_use_admin

    return user.is_authenticated and user.is_superuser and can_use_admin(user)


class Options:
    """The ways to pay for one delivery country, billing country and total (in pounds)."""

    def __init__(self, country, billing_country, total, user):
        self.country, self.billing = code_for(country), code_for(billing_country or country)
        self.total = total
        self.providers = [p for p in PaymentProvider.objects.filter(is_enabled=True) if self._fits(p, user)]
        self.currencies = []
        wanted = set().union(*(p.charges for p in self.providers)) if self.providers else set()
        if wanted - {BASE} and total > 0:
            rates.refresh()
        self._offers = {}
        for currency in Currency.objects.filter(is_active=True, code__in=wanted):
            if offers := self._for(currency):
                self._offers[currency.code] = offers
                self.currencies.append(currency)

    def _fits(self, provider, user):
        return bool(self.country and self.billing and not provider.problems
                    and (provider.is_live or not provider.is_online or is_tester(user))
                    and provider.delivers_to(self.country) and provider.delivers_to(self.billing)
                    and (provider.min_total is None or self.total >= provider.min_total)
                    and (provider.max_total is None or self.total <= provider.max_total)
                    and (self.total > 0 or not provider.is_online))

    def _for(self, currency):
        if not currency.is_fresh:
            return []
        amount, found = currency.convert(self.total), []
        for provider in self.providers:
            methods = tuple(m for m in provider.active_methods if m.fits(provider, self.billing, currency.code))
            if currency.code in provider.charges and (methods or not provider.gateway.methods) and (amount > 0 or self.total == 0):
                found.append(Offer(provider, currency, amount, methods))
        return found

    def currency(self, wanted=""):
        """The wanted currency when it can be used, else pounds, else the first one."""
        by_code = {c.code: c for c in self.currencies}
        return by_code.get(wanted) or by_code.get(BASE) or (self.currencies[0] if self.currencies else None)

    def offers(self, currency_code):
        return self._offers.get(currency_code, [])

    def find(self, provider_code, currency_code):
        return next((o for o in self.offers(currency_code) if o.code == provider_code), None)
