def dashboard_counts(request):
    """Badge numbers and theme for the dashboard (only computed on dashboard pages for staff)."""
    if not request.path.startswith("/dashboard/") or not getattr(getattr(request, "user", None), "is_staff", False):
        return {}
    from apps.appointments.models import Appointment
    from apps.orders.models import Order
    from apps.products.models import Review
    from apps.website.models import ContactMessage, CustomStyle

    from .models import DashboardTheme

    dashboard_css = CustomStyle.objects.filter(scope=CustomStyle.Scope.DASHBOARD).first()
    css = ""
    if dashboard_css:
        preview = request.GET.get("css_preview") == str(dashboard_css.pk) and request.user.has_perm("website.change_customstyle")
        if preview:
            css = dashboard_css.draft_css if dashboard_css.is_active else ""
        elif dashboard_css.is_active:
            css = dashboard_css.css
    return {
        "badge": {
            "orders": Order.objects.filter(status=Order.Status.PENDING).count(),
            "reviews": Review.objects.pending().count(),
            "appointments": Appointment.objects.filter(status=Appointment.Status.REQUESTED).count(),
            "messages": ContactMessage.objects.filter(is_read=False).count(),
        },
        "dashboard_theme": DashboardTheme.load(),
        "dashboard_custom_css": CustomStyle.safe(css),
    }
