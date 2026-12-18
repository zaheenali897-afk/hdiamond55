from django import forms

from .payments import enabled_gateways


class CheckoutForm(forms.Form):
    full_name = forms.CharField(max_length=120)
    email = forms.EmailField()
    phone = forms.CharField(max_length=40)
    line1 = forms.CharField(label="Address line 1", max_length=200)
    line2 = forms.CharField(label="Address line 2", max_length=200, required=False)
    city = forms.CharField(max_length=100)
    postcode = forms.CharField(max_length=20)
    country = forms.CharField(max_length=60, initial="United Kingdom")
    billing_same_as_shipping = forms.BooleanField(label="Billing address is the same as the delivery address",
                                                  required=False, initial=True)
    billing_name = forms.CharField(label="Name on the billing address", max_length=120, required=False)
    billing_line1 = forms.CharField(label="Billing address line 1", max_length=200, required=False)
    billing_line2 = forms.CharField(label="Billing address line 2", max_length=200, required=False)
    billing_city = forms.CharField(label="Billing city", max_length=100, required=False)
    billing_postcode = forms.CharField(label="Billing postcode", max_length=20, required=False)
    billing_country = forms.CharField(label="Billing country", max_length=60, required=False, initial="United Kingdom")
    customer_note = forms.CharField(label="Order notes (optional)", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    payment_method = forms.ChoiceField(widget=forms.RadioSelect)
    save_address = forms.BooleanField(label="Save this address to my account", required=False, initial=True)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["payment_method"].choices = [(g.code, g.label) for g in enabled_gateways()]
        self.fields["payment_method"].initial = enabled_gateways()[0].code
        if not (user and user.is_authenticated):
            del self.fields["save_address"]

    BILLING_FIELDS = ["billing_name", "billing_line1", "billing_line2", "billing_city", "billing_postcode", "billing_country"]

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("billing_same_as_shipping"):
            for name in self.BILLING_FIELDS:
                cleaned[name] = ""
        else:
            for name in ("billing_line1", "billing_city", "billing_postcode", "billing_country"):
                if not (cleaned.get(name) or "").strip():
                    self.add_error(name, "Please fill in the billing address (or tick “same as delivery”).")
        return cleaned
