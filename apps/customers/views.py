from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from apps.dashboard.middleware import shorten_session
from apps.dashboard.owner import can_use_admin, email_can_be_sent
from apps.orders.models import Order

from . import email_change
from .forms import AddressForm, LoginForm, ProfileForm, RegisterForm
from .throttle import form_allowed, within_limit

TOO_MANY = "Too many attempts from your connection. Please try again in an hour, or call us."


def register(request):
    if request.user.is_authenticated:
        return redirect("customers:account")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and not form_allowed(request, "register", 15):  # also counts tries that find an account
        messages.error(request, TOO_MANY)
        form = RegisterForm()
    elif request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, f"Welcome, {user.first_name}! Your account is ready.")
        next_url = request.GET.get("next", "")
        # Only pages of this website: a crafted link must never send a new customer to another site.
        if url_has_allowed_host_and_scheme(next_url, {request.get_host()}, require_https=request.is_secure()):
            return redirect(next_url)
        return redirect("customers:account")
    return render(request, "accounts/register.html", {"form": form})


class CustomerLoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        if can_use_admin(self.request.user):
            shorten_session(self.request)
        return response

    def get_default_redirect_url(self):
        """The owner signs in here too (there is no separate admin form) and goes straight to the dashboard."""
        return reverse("dashboard:home") if can_use_admin(self.request.user) else super().get_default_redirect_url()

    def get_context_data(self, **kwargs):
        # Django's LoginView adds its own "site" (django.contrib.sites) and "site_name". Template context wins over
        # context processors, so they replaced this shop's site settings and emptied the header, the footer and the
        # brand colours on the sign-in page only.
        context = super().get_context_data(**kwargs)
        context.pop("site", None)
        context.pop("site_name", None)
        return context


class CustomerLogoutView(auth_views.LogoutView):
    next_page = reverse_lazy("home")


class CustomerPasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("customers:account")

    def form_valid(self, form):
        messages.success(self.request, "Your password was changed.")
        return super().form_valid(form)


class CustomerPasswordResetView(auth_views.PasswordResetView):
    template_name = "accounts/password_reset_form.html"
    email_template_name = "accounts/password_reset_email.txt"
    subject_template_name = "accounts/password_reset_subject.txt"
    success_url = reverse_lazy("customers:password_reset_done")

    def form_valid(self, form):
        if not form_allowed(self.request, "password-reset", 10):
            messages.error(self.request, TOO_MANY)
            return redirect("customers:password_reset")
        if not within_limit("password-reset", 3, timedelta(hours=1), "email", form.cleaned_data["email"].strip().lower()):
            return redirect(self.success_url)  # the same answer as always: it says nothing about the account
        return super().form_valid(form)


@login_required
def account(request):
    orders = request.user.orders.prefetch_related("items")[:5]
    return render(request, "accounts/account.html", {
        "orders": orders,
        "default_address": request.user.addresses.filter(is_default=True).first(),
        "appointments": request.user.appointments.all()[:3],
    })


@login_required
def profile_edit(request):
    form = ProfileForm(request.POST or None, request=request)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your details were updated.")
        if form.new_email:
            if not form_allowed(request, "email-change", 5, form.new_email, 3):
                messages.error(request, "Your email address was not changed: too many attempts. Please try again in an hour.")
            elif email_can_be_sent() and email_change.send_link(request, form.new_email):
                messages.info(request, f"We sent a link to {form.new_email}. Open it to start using that address; until then "
                                       "your current one stays.")
            else:
                messages.error(request, "Your email address was not changed: the confirmation email could not be sent. "
                                        "Please try again later, or call us.")
        return redirect("customers:account")
    return render(request, "accounts/profile_form.html", {"form": form})


@login_required
@never_cache
def email_confirm(request, token):
    """The link sent to a new address. Opening it only shows a button, so a mail scanner can't use it up."""
    if request.method == "POST" and (email := email_change.complete(request.user, token)):
        messages.success(request, f"Done. Your account now uses {email}.")
        return redirect("customers:account")
    new_email = email_change.read_link(request.user, token) if request.method != "POST" else None
    return render(request, "accounts/email_confirm.html", {"new_email": new_email})


@login_required
def address_list(request):
    return render(request, "accounts/addresses.html", {"addresses": request.user.addresses.all()})


@login_required
def address_form(request, pk=None):
    address = get_object_or_404(request.user.addresses, pk=pk) if pk else None
    form = AddressForm(request.POST or None, instance=address)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.user = request.user
        obj.save()
        messages.success(request, "Address saved.")
        return redirect("customers:addresses")
    return render(request, "accounts/address_form.html", {"form": form, "address": address})


@login_required
@require_POST
def address_delete(request, pk):
    address = get_object_or_404(request.user.addresses, pk=pk)
    was_default = address.is_default
    address.delete()
    if was_default:
        nxt = request.user.addresses.first()
        if nxt:
            nxt.is_default = True
            nxt.save()
    messages.success(request, "Address deleted.")
    return redirect("customers:addresses")


@login_required
def order_list(request):
    return render(request, "accounts/orders.html", {"orders": request.user.orders.prefetch_related("items")})


@login_required
def order_detail(request, number):
    order = get_object_or_404(Order.objects.prefetch_related("items"), number=number, user=request.user)
    return render(request, "accounts/order_detail.html", {"order": order})
