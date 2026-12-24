from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from apps.dashboard.owner import current_owner

from .models import Address
from .throttle import ThrottledLoginMixin

User = get_user_model()


class RegisterForm(UserCreationForm):
    """Sign up with email + password. The email is also stored as the username."""

    first_name = forms.CharField(max_length=60, widget=forms.TextInput(attrs={"autocomplete": "given-name"}))
    last_name = forms.CharField(max_length=60, widget=forms.TextInput(attrs={"autocomplete": "family-name"}))
    email = forms.EmailField(widget=forms.EmailInput(attrs={"autocomplete": "email"}))

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists() or User.objects.filter(username__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Please sign in.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return user


class LoginForm(ThrottledLoginMixin, AuthenticationForm):
    username = forms.CharField(label="Email", widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "email"}))


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        owner = current_owner()
        if self.instance.is_superuser or (owner and owner.user_id == self.instance.pk):
            self.fields["email"].disabled = True  # a posted value is ignored
            self.fields["email"].help_text = "Change this in Admin dashboard › Settings › Owner email settings."

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if self.fields["email"].disabled:
            return self.instance.email
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this email.")
        return email


class AddressForm(forms.ModelForm):
    class Meta:
        model = Address
        fields = ["full_name", "phone", "line1", "line2", "city", "postcode", "country", "is_default"]
        labels = {"is_default": "Use as my default address"}
