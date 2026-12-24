from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models

from apps.website.models import SingletonModel

hex_colour = RegexValidator(r"^#[0-9A-Fa-f]{6}$", "Use a colour code like #1D2B4A.")


def colour(default, label):
    return models.CharField(label, max_length=7, default=default, validators=[hex_colour])


class DashboardTheme(SingletonModel):
    """Colours of the ADMIN DASHBOARD only (the public website is never affected).
    Each field becomes a CSS variable used by static/css/dashboard.css."""

    # field name -> (CSS variable, default, label)
    VARIABLES = {
        "main_background": ("--d-bg", "#F7F5F1", "Main dashboard background"),
        "sidebar_background": ("--d-sidebar-bg", "#1D2B4A", "Sidebar background"),
        "sidebar_text": ("--d-sidebar-text", "#E8EAF0", "Sidebar text"),
        "active_menu": ("--d-active", "#B8955D", "Active menu item"),
        "header_background": ("--d-header-bg", "#FFFFFF", "Header (top bar) background"),
        "header_text": ("--d-header-text", "#1F2937", "Header text"),
        "primary_button": ("--d-primary", "#B8955D", "Primary button"),
        "secondary_button": ("--d-secondary", "#1D2B4A", "Secondary button"),
        "card_background": ("--d-card-bg", "#FFFFFF", "Card background"),
        "card_border": ("--d-card-border", "#E5E7EB", "Card border"),
        "table_header": ("--d-table-head", "#FAFAF8", "Table header"),
        "table_background": ("--d-table-bg", "#FFFFFF", "Table background"),
        "text": ("--d-text", "#1F2937", "Text colour"),
        "success": ("--d-success", "#1F7A4D", "Success colour"),
        "warning": ("--d-warning", "#B54708", "Warning colour"),
        "error": ("--d-error", "#B42318", "Error colour"),
        "input_background": ("--d-input-bg", "#FFFFFF", "Input background"),
        "input_border": ("--d-input-border", "#D8DCE3", "Input border"),
        "accent": ("--d-accent", "#B8955D", "Accent colour"),
    }

    main_background = colour("#F7F5F1", "Main dashboard background")
    sidebar_background = colour("#1D2B4A", "Sidebar background")
    sidebar_text = colour("#E8EAF0", "Sidebar text")
    active_menu = colour("#B8955D", "Active menu item")
    header_background = colour("#FFFFFF", "Header (top bar) background")
    header_text = colour("#1F2937", "Header text")
    primary_button = colour("#B8955D", "Primary button")
    secondary_button = colour("#1D2B4A", "Secondary button")
    card_background = colour("#FFFFFF", "Card background")
    card_border = colour("#E5E7EB", "Card border")
    table_header = colour("#FAFAF8", "Table header")
    table_background = colour("#FFFFFF", "Table background")
    text = colour("#1F2937", "Text colour")
    success = colour("#1F7A4D", "Success colour")
    warning = colour("#B54708", "Warning colour")
    error = colour("#B42318", "Error colour")
    input_background = colour("#FFFFFF", "Input background")
    input_border = colour("#D8DCE3", "Input border")
    accent = colour("#B8955D", "Accent colour")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = verbose_name_plural = "dashboard theme"

    def __str__(self):
        return "Dashboard theme"

    def clean(self):
        for name in self.VARIABLES:
            value = getattr(self, name) or ""
            if not hex_colour.regex.match(value):
                raise ValidationError({name: "Use a colour code like #1D2B4A."})

    @property
    def css_variables(self):
        return [(var, getattr(self, name)) for name, (var, _, _) in self.VARIABLES.items()]

    def reset(self):
        for name, (_, default, _) in self.VARIABLES.items():
            setattr(self, name, default)
        self.save()


class OwnerAccount(SingletonModel):
    """The ONE account with full admin rights, and its authorised email (see owner.py). Never hard-coded elsewhere."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    email = models.EmailField(blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    changed_at = models.DateTimeField(null=True, blank=True)
    staff_allowed = models.BooleanField(default=False)  # may limited staff accounts open the admin area too?

    def __str__(self):
        return "Owner account"


class OwnerEmailChange(models.Model):
    """One row per verification code sent; also the history of changes. The code itself is never stored."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    old_email = models.EmailField(blank=True)
    new_email = models.EmailField()
    code_hash = models.CharField(max_length=64, editable=False)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    verified_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)  # used, cancelled, replaced or too many wrong codes
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-pk"]

    def __str__(self):
        return f"Owner email change {self.pk}"
