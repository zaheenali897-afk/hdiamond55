from django import forms

from .media import product_colours
from .photos import without_hidden_data
from .models import MetalColour, ProductVariation, Review, RingSize, StoneOption


class AddToCartForm(forms.Form):
    colour = forms.ModelChoiceField(queryset=MetalColour.objects.none(), required=False)
    size = forms.ModelChoiceField(queryset=RingSize.objects.none(), required=False, empty_label="Choose Your Ring Size")
    variation = forms.ModelChoiceField(queryset=ProductVariation.objects.none(), required=False)
    stone = forms.ModelChoiceField(queryset=StoneOption.objects.none(), required=False)
    quantity = forms.IntegerField(min_value=1, max_value=10, initial=1)

    SIZE_UNKNOWN = "unknown"  # the "I don't know" option of your original size list

    def __init__(self, data=None, *args, product, **kwargs):
        self.size_unknown = bool(data is not None and data.get("size") == self.SIZE_UNKNOWN)
        if self.size_unknown:  # "I don't know": the order is placed and we confirm the size with the customer
            data = data.copy()
            data["size"] = ""
        super().__init__(data, *args, **kwargs)
        self.product = product
        # "Choose your stone": only the stones offered with this product
        self.fields["stone"].queryset = product.stone_options.filter(is_active=True)
        self.fields["stone"].error_messages["invalid_choice"] = "That stone is not available for this ring."
        if product.is_variable:
            # Variable products: the customer picks one option per attribute; the matching variation is used.
            for name in ("colour", "size"):
                self.fields[name].required = False
            self.fields["variation"].queryset = product.variations.filter(is_active=True)
            self.attributes = list(product.variation_attributes.filter(is_active=True))
            return
        colours = MetalColour.objects.filter(pk__in=[c.pk for c in product_colours(product)])  # those the page offers
        sizes = product.ring_sizes.filter(is_active=True)
        self.fields["colour"].queryset = colours
        self.fields["size"].queryset = sizes
        self.fields["colour"].required = colours.exists()
        self.fields["size"].required = sizes.exists() and not self.size_unknown
        self.fields["size"].error_messages["required"] = "Please choose a ring size."
        self.fields["colour"].error_messages["required"] = "Please choose a metal colour."

    def clean(self):
        cleaned = super().clean()
        if not self.product.is_variable:
            cleaned["variation"] = None
            return cleaned
        variation = cleaned.get("variation")
        if variation is None:
            # No JavaScript (or it failed): find the variation from the attribute dropdowns.
            chosen = set()
            for attribute in self.attributes:
                value = self.data.get(f"attr_{attribute.slug}")
                if not value:
                    raise forms.ValidationError(f"Please choose a {attribute.name.lower()}.")
                try:
                    chosen.add(int(value))
                except (TypeError, ValueError):
                    raise forms.ValidationError(f"Please choose a {attribute.name.lower()}.")
            for candidate in self.fields["variation"].queryset.prefetch_related("attribute_values"):
                if {v.pk for v in candidate.attribute_values.all()} == chosen:
                    variation = candidate
                    break
        if variation is None:
            raise forms.ValidationError("That combination is not available. Please choose different options.")
        if not variation.is_purchasable:
            raise forms.ValidationError("Sorry, that option is not available at the moment.")
        quantity = cleaned.get("quantity") or 1
        if not variation.can_supply(quantity):
            raise forms.ValidationError(f"Sorry, only {variation.stock_quantity} of this option are available.")
        cleaned["variation"] = variation
        cleaned["colour"] = cleaned["size"] = None
        return cleaned


class ReviewForm(forms.ModelForm):
    """The public "Send review" form. Reviews always start as Pending — only staff can approve them."""

    website = forms.CharField(required=False, widget=forms.TextInput(attrs={
        "autocomplete": "off", "tabindex": "-1"}), label="Leave this empty")  # honeypot against spam bots

    class Meta:
        model = Review
        fields = ["name", "email", "rating", "title", "body", "photo"]
        widgets = {"rating": forms.RadioSelect, "body": forms.Textarea(attrs={"rows": 4}),
                   "photo": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"})}
        labels = {"body": "Your review", "name": "Your name", "email": "Your email (not shown)",
                  "photo": "Add a photo (optional)"}
        help_texts = {"photo": "JPG, PNG or WebP, up to 15 MB."}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user is not None and user.is_authenticated:
            # Signed-in customers use their account details.
            self.fields["name"].required = False
            self.fields["name"].initial = user.get_full_name() or user.first_name
            del self.fields["email"]
        else:
            self.fields["name"].required = True
            self.fields["email"].required = True
        self.fields["title"].max_length = 120
        self.fields["body"].min_length = 10

    def clean_website(self):
        if self.cleaned_data.get("website"):
            raise forms.ValidationError("Spam detected.")
        return ""

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and hasattr(photo, "content_type") and photo.content_type not in (
                "image/jpeg", "image/png", "image/webp"):
            raise forms.ValidationError("Please upload a JPG, PNG or WebP photo.")
        return without_hidden_data(photo) if photo else photo

    def clean_body(self):
        body = (self.cleaned_data.get("body") or "").strip()
        if body.count("http://") + body.count("https://") > 2:
            raise forms.ValidationError("Please remove the links from your review.")
        return body
