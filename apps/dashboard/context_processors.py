def dashboard_counts(request):
    """Badge numbers and theme for the dashboard (only computed on dashboard pages for staff)."""
    if not request.path.startswith("/dashboard/") or not getattr(getattr(request, "user", None), "is_staff", False):
        return {}
    from apps.appointments.models import Appointment
    from apps.orders.models import Order
    from apps.products.models import Review
    from apps.website.models import ContactMessage, CustomStyle

    from . import permissions
    from .models import DashboardTheme

    dashboard_css = CustomStyle.objects.filter(scope=CustomStyle.Scope.DASHBOARD).first()
    css = ""
    if dashboard_css:
        preview = request.GET.get("css_preview") == str(dashboard_css.pk) and request.user.has_perm("website.change_customstyle")
        if preview:
            css = dashboard_css.draft_css if dashboard_css.is_active else ""
        elif dashboard_css.is_active:
            css = dashboard_css.css
    badges = {
        "orders": ("orders.view_order", Order.objects.filter(status=Order.Status.PENDING)),
        "reviews": ("products.view_review", Review.objects.pending()),
        "appointments": ("appointments.view_appointment", Appointment.objects.filter(status=Appointment.Status.REQUESTED)),
        "messages": ("website.view_contactmessage", ContactMessage.objects.filter(is_read=False)),
    }
    return {
        "badge": {name: rows.count() for name, (needed, rows) in badges.items() if permissions.has(request.user, needed)},
        "dashboard_theme": DashboardTheme.load(),
        "dashboard_custom_css": CustomStyle.safe(css),
    }
