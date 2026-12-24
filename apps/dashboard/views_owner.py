"""Dashboard › Settings › Owner email settings (rules and steps: owner.py)."""
from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model, logout
from django.shortcuts import redirect, render
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters

from apps.customers.throttle import release_attempt, reserve_attempt

from . import owner
from .views import StaffRequiredMixin


class StartForm(forms.Form):
    new_email = forms.EmailField(label="New email address", max_length=150, widget=forms.EmailInput(attrs={"class": "input", "autocomplete": "off"}))
    password = forms.CharField(label="Your current password", strip=False,
                               widget=forms.PasswordInput(attrs={"class": "input", "autocomplete": "current-password"}))


class CodeForm(forms.Form):
    code = forms.CharField(label="6-digit code", max_length=12, widget=forms.TextInput(
        attrs={"class": "input", "inputmode": "numeric", "autocomplete": "one-time-code"}))


class ConfirmForm(forms.Form):
    password = StartForm.base_fields["password"]


@method_decorator([sensitive_post_parameters("password", "code"), never_cache], name="dispatch")
class OwnerEmailView(StaffRequiredMixin, View):
    template_name = "dashboard/owner_email.html"
    actions = ("start", "resend", "verify", "confirm", "cancel", "staff")

    def test_func(self):
        return owner.can_change_owner_email(self.request.user)

    def page(self, form=None, status=200):
        user, record = self.request.user, owner.current_owner()
        change = owner.pending_change(user)
        step = "start" if change is None else "confirm" if change.verified_at else "verify"
        form_class = {"start": StartForm, "verify": CodeForm, "confirm": ConfirmForm}[step]
        others = get_user_model().objects.exclude(pk=user.pk).filter(is_active=True, is_staff=True)
        return render(self.request, self.template_name, {
            "owner": record, "current_email": record.email if record else user.email, "change": change, "step": step,
            "form": form if isinstance(form, form_class) else form_class(), "can_send": owner.email_can_be_sent(),
            "old_username": user.username, "other_admins": others.filter(is_superuser=True), "staff": others.filter(is_superuser=False),
        }, status=status)

    def get(self, request):
        return self.page()

    def post(self, request):
        action = request.POST.get("action")
        if action not in self.actions:
            return self.page(status=400)
        self.form = None
        try:
            return getattr(self, action)(request)
        except owner.OwnerEmailError as error:
            messages.error(request, str(error))
            return self.page(self.form)

    def valid(self, form_class):
        self.form = form_class(self.request.POST)
        if not self.form.is_valid():
            raise owner.OwnerEmailError("Please fill in every field correctly.")
        return self.form.cleaned_data

    def check_password(self, password):
        """Wrong passwords count together with wrong sign-ins (5 per 15 minutes)."""
        user = self.request.user
        if not reserve_attempt(self.request, user.username):
            raise owner.OwnerEmailError("Too many wrong passwords. Please wait 15 minutes and try again.")
        if not user.check_password(password):
            raise owner.OwnerEmailError("Your current password is not correct.")
        release_attempt(self.request, user.username)

    def start(self, request):
        data = self.valid(StartForm)
        self.check_password(data["password"])
        change = owner.send_code(request.user, owner.clean_new_email(request.user, data["new_email"]))
        messages.success(request, f"A code was sent to {change.new_email}.")
        return redirect("dashboard:owner_email")

    def resend(self, request):
        change = owner.pending_change(request.user)
        if change is None or change.verified_at:
            raise owner.OwnerEmailError("This request has expired. Please start again.")
        owner.send_code(request.user, change.new_email)
        messages.success(request, "A new code was sent. The earlier one no longer works.")
        return redirect("dashboard:owner_email")

    def verify(self, request):
        owner.verify_code(request.user, self.valid(CodeForm)["code"])
        messages.success(request, "The new address is verified. One last step.")
        return redirect("dashboard:owner_email")

    def confirm(self, request):
        password = self.valid(ConfirmForm)["password"]
        self.check_password(password)
        change = owner.complete_change(request.user, password)
        notified = owner.notify_old_address(change)
        logout(request)
        messages.success(request, f"Done. Sign in with {change.new_email} and your usual password.")
        if notified is False:
            messages.warning(request, "The notice to the old address could not be delivered.")
        return redirect("customers:login")

    def staff(self, request):
        """Switch limited staff accounts on or off. The owner's password is needed, like for the address."""
        record = owner.current_owner()
        password = self.valid(ConfirmForm)["password"]
        self.form = None
        if record is None:
            raise owner.OwnerEmailError("Finish the steps above first.")
        self.check_password(password)
        record.staff_allowed = not record.staff_allowed
        record.save(update_fields=["staff_allowed"])
        messages.success(request, "Staff accounts can " + ("now open the dashboard." if record.staff_allowed else "no longer open the dashboard."))
        return redirect("dashboard:owner_email")

    def cancel(self, request):
        owner.cancel_change(request.user)
        messages.success(request, "Cancelled. The owner email was not changed.")
        return redirect("dashboard:owner_email")
