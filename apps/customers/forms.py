from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from apps.dashboard.owner import current_owner
from apps.payments.countries import CountryField

from .email_change import is_taken
from .models import Address
from .throttle import ThrottledLoginMixin, release_attempt, reserve_attempt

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
    """The names are saved at once. A new email address needs the password, and is only used after the link sent to it was
    opened: it is kept in `new_email` and never saved here (see email_change.py)."""

    current_password = forms.CharField(
        label="Current password", required=False, strip=False, help_text="Only needed to change your email address.",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))
    new_email = ""

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]

    def __init__(self, *args, request, **kwargs):
        self.request = request
        super().__init__(*args, instance=request.user, **kwargs)
        owner = current_owner()
        if self.instance.is_superuser or (owner and owner.user_id == self.instance.pk):
            self.fields["email"].disabled = True  # a posted value is ignored
            self.fields["email"].help_text = "Change this in Admin dashboard › Settings › Owner email settings."
            del self.fields["current_password"]

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if self.fields["email"].disabled or email == self.instance.email.lower():
            return self.instance.email
        if is_taken(self.instance, email):
            raise forms.ValidationError("Another account already uses this email.")
        self.new_email = email
        return self.instance.email  # stays the same until the new address is confirmed

    def clean_current_password(self):
        password, username = self.cleaned_data["current_password"], self.instance.get_username()
        if self.new_email:
            if not password:
                raise forms.ValidationError("Enter your current password to change your email address.")
            if not reserve_attempt(self.request, username):  # counted together with wrong sign-ins
                raise forms.ValidationError("Too many wrong passwords. Please wait 15 minutes and try again.")
            if not self.instance.check_password(password):
                raise forms.ValidationError("Your current password is not correct.")
            release_attempt(self.request, username)
        return password


class AddressForm(forms.ModelForm):
    country = CountryField()

    class Meta:
        model = Address
        fields = ["full_name", "phone", "line1", "line2", "city", "postcode", "country", "is_default"]
        labels = {"is_default": "Use as my default address"}
