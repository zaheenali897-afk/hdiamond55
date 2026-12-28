"""Dashboard › Payments (owner only): ways to pay and currencies. The rules are in apps/payments."""
import logging

from django import forms
from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters

from apps.customers.throttle import release_attempt, reserve_attempt
from apps.payments import gateways, rates
from apps.payments.countries import NAMES, choices
from apps.payments.gateways.base import GatewayError
from apps.payments.gateways.planned import PLANNED
from apps.payments.models import BASE, Currency, PaymentProvider

from .forms import DashboardModelForm
from .views import StaffRequiredMixin

log = logging.getLogger(__name__)
KEY = "key_"


class ProviderForm(DashboardModelForm):
    """The provider's own fields (keys, ways to pay) come from its Gateway class, so a new provider needs no new form."""

    methods = forms.MultipleChoiceField(label="Ways to pay", required=False, widget=forms.CheckboxSelectMultiple)
    currencies = forms.MultipleChoiceField(label="Currencies your account may charge", required=False, widget=forms.CheckboxSelectMultiple)
    countries = forms.MultipleChoiceField(label="Countries", required=False, widget=forms.CheckboxSelectMultiple, choices=choices("code"))
    merchant_country = forms.ChoiceField(label="Country your merchant account is registered in", required=False,
                                         choices=[("", "Choose a country"), *choices("code")])

    class Meta:
        model = PaymentProvider
        fields = ["name", "description", "is_live", "merchant_country", "methods", "currencies", "reach", "countries", "min_total",
                  "max_total", "confirmed", "sort_order"]

    def __init__(self, *args, user, request, **kwargs):
        super().__init__(*args, **kwargs)
        self.user, self.request = user, request
        gateway, self.saved_keys = self.instance.gateway, self.instance.keys
        self.before = (self.instance.is_live, self.instance.merchant_country)
        if gateway.online:
            country = self.instance.merchant_country
            self.fields["methods"].choices = [
                (m.key, m.label + ("" if m.open_to_merchant(country) or not country else f" (not for accounts in {NAMES.get(country, country)})"))
                for m in gateway.methods]
        else:
            for name in ("is_live", "merchant_country", "confirmed", "methods"):
                del self.fields[name]
        told = self.instance.facts.get("currencies")
        self.fields["currencies"].choices = [
            (c.code, f"{c}{'' if c.is_active else ' (switched off under Currencies)'}") for c in Currency.objects.all()
            if gateway.takes_currency(c.code, self.instance.merchant_country) and (not told or c.code in told)]
        if gateway.currencies and len(gateway.currencies) == 1:
            del self.fields["currencies"]
        for key in gateway.keys:
            saved = self.saved_keys.get(key.name, "")
            attrs = {"class": "input", "autocomplete": "new-password" if key.secret else "off", "spellcheck": "false"}
            if key.secret and saved:
                attrs["placeholder"] = "Saved. Leave empty to keep it."
            widget = forms.Textarea(attrs={**attrs, "rows": 5}) if key.long else (forms.PasswordInput if key.secret else forms.TextInput)(attrs=attrs)
            self.fields[KEY + key.name] = forms.CharField(label=key.label + ("" if key.required else " (recommended)"), help_text=key.help, required=False,
                                                          max_length=3000 if key.long else 300, widget=widget,
                                                          initial="" if key.secret else saved)
        self.fields["password"] = forms.CharField(
            label="Your current password", required=False, strip=False,
            help_text="Only needed when you change a key, the instructions or live mode.",
            widget=forms.PasswordInput(attrs={"class": "input", "autocomplete": "current-password"}))

    @property
    def key_fields(self):
        return [self[name] for name in self.fields if name.startswith(KEY)]

    @property
    def webhook_url(self):
        if self.instance.pk and self.instance.is_online:
            return self.request.build_absolute_uri(reverse("payments:webhook", args=[self.instance.code]))
        return ""

    def clean(self):
        data = super().clean()
        if data.get("min_total") and data.get("max_total") and data["min_total"] > data["max_total"]:
            self.add_error("max_total", "This is less than the lowest amount.")
        if data.get("reach") != PaymentProvider.Reach.ALL and not data.get("countries"):
            self.add_error("countries", "Choose at least one country, or “All countries”.")
        self.new_keys = dict(self.saved_keys)
        for key in self.instance.gateway.keys:
            typed = (data.get(KEY + key.name) or "").strip()
            if typed or not key.secret:
                self.new_keys[key.name] = typed
        self.keys_changed = self.new_keys != self.saved_keys and any(self.new_keys.values())
        if not self.errors and (self.keys_changed or data.get("is_live", self.before[0]) != self.before[0]):
            self._check_password(data.get("password") or "")
        return data

    def _check_password(self, password):
        """These settings decide where the money goes. Wrong passwords count together with wrong sign-ins."""
        name = self.user.get_username()
        if not password:
            self.add_error("password", "Enter your current password to change this.")
        elif not reserve_attempt(self.request, name):
            self.add_error("password", "Too many wrong passwords. Please wait 15 minutes and try again.")
        elif not self.user.check_password(password):
            self.add_error("password", "Your current password is not correct.")
        else:
            release_attempt(self.request, name)

    def save(self, commit=True):
        provider = super().save(commit=False)
        if self.keys_changed:
            provider.set_keys(self.new_keys)
        if self.keys_changed or (provider.is_live, provider.merchant_country) != self.before:
            provider.tested_at, provider.facts = None, {}
        provider.save()
        return provider


def run_test(request, provider):
    """“Test connection”: ask the provider if the saved keys work, and remember what it says about the account."""
    try:
        facts = provider.gateway.test(provider) or {}
    except GatewayError as error:
        PaymentProvider.objects.filter(pk=provider.pk).update(tested_at=None)
        messages.error(request, f"{provider.gateway.label}: {error}")
        return False
    PaymentProvider.objects.filter(pk=provider.pk).update(tested_at=timezone.now(), facts=facts)
    messages.success(request, f"{provider.gateway.label}: the keys are filled in. Now finish one test payment on your website."
                     if provider.gateway.needs_trial else f"{provider.gateway.label}: the connection works.")
    return True


class PaymentsView(StaffRequiredMixin, View):
    def get(self, request):
        providers = list(PaymentProvider.objects.all())
        for provider in providers:
            provider.used_currencies = sorted(provider.charges) if provider.gateway else []
        return render(request, "dashboard/payments/list.html", {
            "providers": providers, "gateways": gateways.every(), "planned": PLANNED, "currencies": Currency.objects.all(), "base": BASE})

    def post(self, request):
        """The buttons of the list."""
        action = request.POST.get("action")
        if action == "rates":
            problems = rates.refresh(force=True)
            for problem in problems:
                messages.warning(request, problem)
            if not problems:
                messages.success(request, "Exchange rates updated.")
            return redirect("dashboard:payments")
        provider = get_object_or_404(PaymentProvider, pk=request.POST.get("provider") if request.POST.get("provider", "").isdigit() else 0)
        if action == "toggle":
            if not provider.is_enabled and provider.problems:
                messages.error(request, f"{provider} can't be switched on yet: {' '.join(provider.problems)}")
            else:
                provider.is_enabled = not provider.is_enabled
                provider.save(update_fields=["is_enabled", "updated_at"])
                messages.success(request, f"{provider} is now {'on' if provider.is_enabled else 'off'}.")
        elif action == "test" and provider.is_online:
            run_test(request, provider)
        elif action == "delete":
            if provider.payments.exists():
                messages.error(request, f"{provider} has payments, so it can't be deleted. Switch it off instead.")
            else:
                provider.delete()
                messages.success(request, f"{provider} deleted.")
        else:
            raise Http404
        return redirect("dashboard:payments")


@method_decorator([sensitive_post_parameters(), never_cache], name="dispatch")
class PaymentProviderView(StaffRequiredMixin, View):
    """Add (with the key of a gateway) or edit one way to pay."""

    def provider(self, pk, adapter):
        if pk:
            provider = get_object_or_404(PaymentProvider, pk=pk)
            if provider.gateway is None:
                raise Http404
            return provider
        gateway = gateways.get(adapter)
        if gateway is None:
            raise Http404
        methods = [m.key for m in gateway.methods]
        return PaymentProvider(adapter=adapter, sort_order=gateway.order, is_live=not gateway.online,
                               **{"name": gateway.label, "methods": methods, "currencies": [BASE] if gateway.takes_currency(BASE) else [], **gateway.defaults})

    def page(self, provider, form):
        return render(self.request, "dashboard/payments/provider.html", {"provider": provider, "gateway": provider.gateway, "form": form})

    def get(self, request, pk=None, adapter=None):
        provider = self.provider(pk, adapter)
        return self.page(provider, ProviderForm(instance=provider, user=request.user, request=request))

    def post(self, request, pk=None, adapter=None):
        provider = self.provider(pk, adapter)
        form = ProviderForm(request.POST, instance=provider, user=request.user, request=request)
        if not form.is_valid():
            messages.error(request, "Nothing was saved yet. Please correct the marked fields.")
            return self.page(self.provider(pk, adapter), form)
        provider = form.save()
        log.info("Payment provider %s saved by user %s (keys changed: %s, live: %s).", provider.code, request.user.pk, form.keys_changed, provider.is_live)
        messages.success(request, f"{provider} saved.")
        if provider.is_online and not provider.tested_at and any("Test connection" in p for p in provider.problems):
            run_test(request, provider)
            provider.refresh_from_db()
        for problem in provider.problems:
            messages.warning(request, problem)
        return redirect("dashboard:payment_provider", pk=provider.pk)


class CurrencyForm(DashboardModelForm):
    class Meta:
        model = Currency
        fields = ["code", "name", "symbol", "source", "rate", "is_active", "sort_order"]
        help_texts = {"rate": "Only for a rate you set yourself. It is used for 30 days, then you check it again.",
                      "source": "Automatic: European Central Bank, or ExchangeRate-API for currencies it doesn't publish.",
                      "is_active": "Customers see it when one of your providers can charge it in their country."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["code"].disabled = True
        if self.instance.is_base:
            for name in ("source", "rate", "is_active"):
                del self.fields[name]

    def clean_code(self):
        return self.cleaned_data["code"].upper()


class CurrencyView(StaffRequiredMixin, View):
    def page(self, form):
        return render(self.request, "dashboard/payments/currency.html", {"form": form, "currency": form.instance})

    def get(self, request, pk=None):
        return self.page(CurrencyForm(instance=get_object_or_404(Currency, pk=pk) if pk else None))

    def post(self, request, pk=None):
        form = CurrencyForm(request.POST, instance=get_object_or_404(Currency, pk=pk) if pk else None)
        if not form.is_valid():
            return self.page(form)
        currency = form.save()
        if "rate" in form.changed_data or "source" in form.changed_data:
            if currency.source == Currency.Source.AUTO:  # a hand-set rate is not a daily rate
                Currency.objects.filter(pk=currency.pk).update(rate=None, rate_at=None, rate_from="", rate_tried_at=None)
        if currency.is_active and currency.source == Currency.Source.AUTO and not currency.is_base:
            for problem in rates.refresh():
                messages.warning(request, problem)
        messages.success(request, f"{currency.code} saved.")
        return redirect("dashboard:payments")
