"""Countries, currencies, keys, rates and who may see what."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import AnonymousUser
from django.test import TestCase
from django.utils import timezone

from apps.payments import gateways, keys, rates
from apps.payments.countries import NAMES, CountryField, code_for
from apps.payments.eligibility import Options
from apps.payments.gateways.stripe import EEA
from apps.payments.models import Currency, PaymentProvider

from .web import Web, with_rates

NOBODY = AnonymousUser()


def ready(adapter, merchant="GB", currencies=("GBP", "USD", "EUR"), **more):
    gateway = gateways.get(adapter)
    provider = PaymentProvider(**{"adapter": adapter, "name": gateway.label, "is_enabled": True, "is_live": True, "confirmed": True,
                                  "merchant_country": merchant, "methods": [m.key for m in gateway.methods], "currencies": list(currencies),
                                  "tested_at": timezone.now(), "trial_at": timezone.now(), **more})
    provider.set_keys({k.name: f"{k.name}-value" for k in gateway.keys})
    provider.save()
    return provider


class RuleTests(TestCase):
    def setUp(self):
        self.web = with_rates(Web())
        self.web.__enter__()
        self.addCleanup(self.web.__exit__)
        PaymentProvider.objects.filter(code="cod").update(is_enabled=False)

    def offered(self, country, currency="GBP", billing="", total=1000, user=NOBODY):
        return [o.code for o in Options(country, billing, Decimal(total), user).offers(currency)]

    def test_countries(self):
        for text, code in {"United Kingdom": "GB", "uk": "GB", " usa ": "US", "PK": "PK", "United Arab Emirates": "AE", "Narnia": "", "": ""}.items():
            self.assertEqual(code_for(text), code, text)
        self.assertGreater(len(NAMES), 240)
        self.assertEqual(CountryField().clean("UK"), "United Kingdom")
        self.assertEqual(CountryField().choices[0][0], "")

    def test_gateway_limits_use_real_country_codes(self):
        for g in gateways.every():
            for group in (g.merchant_countries, g.customer_countries, g.not_customers, g.not_merchants, *(m.merchants for m in g.methods)):
                self.assertLessEqual(set(group or ()), set(NAMES), g.key)
        self.assertEqual({g.key for g in gateways.every()}, {"stripe", "paypal", "safepay", "jazzcash", "cod", "bank-transfer"})

    def test_keys_are_encrypted_and_unreadable_with_another_secret(self):
        provider = ready("stripe")
        self.assertNotIn("secret_key-value", provider.locked_keys)
        self.assertEqual(provider.keys["secret_key"], "secret_key-value")
        with self.settings(SECRET_KEY="another"):
            self.assertIsNone(keys.unlock(provider.locked_keys))
            self.assertIn("Enter them again", provider.problems[0])
            self.assertEqual(self.offered("GB"), [])

    def test_today_nothing_changes_cash_everywhere_in_pounds_and_no_rates_are_fetched(self):
        PaymentProvider.objects.filter(code="cod").update(is_enabled=True)
        for country in ("United Kingdom", "Pakistan", "United States"):
            options = Options(country, "", Decimal(1000), NOBODY)
            self.assertEqual(([c.code for c in options.currencies], [o.code for o in options.offers("GBP")]), (["GBP"], ["cod"]))
        self.assertEqual(self.web.sent, [])

    def test_customer_country_and_billing_country_are_both_checked(self):
        ready("jazzcash", "PK", ["PKR"])
        self.assertEqual(self.offered("Pakistan", "PKR"), ["jazzcash"])
        self.assertEqual(self.offered("United Kingdom", "PKR"), [])
        self.assertEqual(self.offered("Pakistan", "PKR", billing="United States"), [])
        self.assertEqual(self.offered("", "PKR"), [])

    def test_owner_country_list(self):
        provider = ready("stripe", reach="only", countries=["US", "GB"])
        self.assertEqual((self.offered("United States"), self.offered("France")), (["stripe"], []))
        provider.reach = "except"
        provider.save()
        self.assertEqual((self.offered("United States"), self.offered("France")), ([], ["stripe"]))

    def test_merchant_country_is_separate_from_customer_country(self):
        provider = ready("stripe", merchant="PK")
        self.assertIn("doesn't open merchant accounts in Pakistan", provider.problems[0])
        self.assertEqual(self.offered("United States"), [])
        PaymentProvider.objects.filter(pk=provider.pk).update(merchant_country="AE")
        self.assertEqual(self.offered("Pakistan"), ["stripe"])  # a Pakistani customer may pay a UAE merchant
        self.assertEqual(ready("safepay", merchant="GB").problems[:1], ["Safepay doesn't open merchant accounts in United Kingdom."])

    def test_currency_needs_provider_account_owner_and_rate(self):
        ready("paypal", currencies=["GBP", "USD", "PKR"])
        codes = [c.code for c in Options("United States", "", Decimal(1000), NOBODY).currencies]
        self.assertEqual(codes, ["GBP", "USD"])  # PayPal has no PKR
        Currency.objects.filter(code="USD").update(is_active=False)
        self.assertEqual(self.offered("United States", "USD"), [])
        self.assertEqual(self.offered("United States", "EUR"), [])  # not chosen by the owner

    def test_what_the_provider_said_in_the_test_counts(self):
        ready("stripe", facts={"currencies": ["GBP"]})
        self.assertEqual((self.offered("United States"), self.offered("United States", "USD")), (["stripe"], []))

    def test_card_networks_depend_on_merchant_and_currency(self):
        def methods(merchant, currency):
            PaymentProvider.objects.filter(adapter="stripe").delete()
            ready("stripe", merchant, ["GBP", "USD", "INR"])
            Currency.objects.filter(code="INR").update(is_active=True, source="manual", rate=110, rate_at=timezone.now())
            offers = Options("United States", "", Decimal(1000), NOBODY).offers(currency)
            return {m.key for m in offers[0].methods}
        self.assertIn("discover", methods("GB", "GBP"))
        self.assertNotIn("discover", methods("AE", "GBP"))
        self.assertIn("amex", methods("GB", "USD"))
        self.assertNotIn("amex", methods("GB", "INR"))
        self.assertIn("IS", EEA)
        self.assertNotIn("IS", gateways.get("stripe").merchant_countries)

    def test_order_limits(self):
        ready("stripe", min_total=100, max_total=2000)
        self.assertEqual([bool(self.offered("France", total=t)) for t in (99, 100, 2000, 2001)], [False, True, True, False])

    def test_live_mode_needs_test_confirmation_and_for_some_a_trial(self):
        for change, text in (({"tested_at": None}, "Test connection"), ({"confirmed": False}, "approved"), ({"methods": []}, "way to pay"),
                             ({"currencies": []}, "currency"), ({"merchant_country": ""}, "country")):
            provider = ready("paypal", **change)
            self.assertIn(text, " ".join(provider.problems))
            self.assertNotIn(provider.code, self.offered("France"))
        self.assertIn("test payment", ready("jazzcash", "PK", ["PKR"], trial_at=None).problems[0])
        self.assertEqual(ready("jazzcash", "PK", ["PKR"], trial_at=None, is_live=False).problems, [])

    def test_rates(self):
        ready("stripe", currencies=["GBP", "USD", "PKR", "JPY"])
        Currency.objects.filter(code="JPY").update(is_active=True)
        options = Options("United States", "", Decimal("1234.56"), NOBODY)
        amounts = {c.code: str(options.offers(c.code)[0].amount) for c in options.currencies}
        self.assertEqual(amounts, {"GBP": "1234.56", "USD": "1604.93", "PKR": "456787.20", "JPY": "246912"})
        usd = Currency.objects.get(code="USD")
        self.assertEqual((usd.rate, usd.rate_from), (Decimal("1.3"), "European Central Bank"))  # not the 9 of the second source
        self.assertEqual(Currency.objects.get(code="PKR").rate_from, "ExchangeRate-API")
        sent = len(self.web.sent)
        self.offered("United States", "USD")
        self.assertEqual(len(self.web.sent), sent)  # not asked again

    def test_a_strange_or_old_rate_is_never_used(self):
        rates.refresh(force=True)
        self.web.on("GET", "open.er-api.com", {"result": "success", "base_code": "GBP", "rates": {"PKR": 37, "AED": 4.8, "SAR": 4.9}})
        self.assertIn("PKR", " ".join(rates.refresh(force=True)))
        self.assertEqual(Currency.objects.get(code="PKR").rate, 370)
        self.assertEqual(Currency.objects.get(code="AED").rate, Decimal("4.8"))
        Currency.objects.filter(code="PKR").update(rate_at=timezone.now() - timedelta(days=5), rate_tried_at=timezone.now())
        ready("stripe", currencies=["GBP", "PKR"])
        self.assertEqual(self.offered("Pakistan", "PKR"), [])

    def test_no_internet_never_breaks_the_checkout(self):
        self.web.answers.clear()
        ready("stripe")
        options = Options("United States", "", Decimal(1000), NOBODY)
        self.assertEqual([c.code for c in options.currencies], ["GBP"])
        sent = len(self.web.sent)
        self.offered("United States")
        self.assertEqual(len(self.web.sent), sent)  # no new try at once

    def test_three_decimal_currencies_are_refused(self):
        with self.assertRaises(Exception):
            Currency(code="KWD", name="Dinar", source="manual", rate=1).full_clean()
