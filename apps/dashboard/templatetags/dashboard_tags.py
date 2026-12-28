import datetime
from decimal import Decimal

from django import template
from django.db.models.fields.files import FieldFile
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()


@register.filter
def can_open(request, page):
    """{% if request|can_open:'order_list' %} or, for the pages of resources.py, 'resource_list coupons'."""
    from apps.dashboard.permissions import allowed
    name, _, resource = page.partition(" ")
    return allowed(request.user, name, {"resource": resource})


@register.simple_tag
def cell(obj, attr):
    """Render one table cell for the generic dashboard lists."""
    if attr == "swatch":
        if obj.swatch_image:
            return format_html('<span class="swatch lg" style="background-image:url({})"></span>', obj.swatch_image.url)
        return format_html('<span class="swatch lg" style="background:{}"></span>', obj.hex_code or "#eee")
    display = getattr(obj, f"get_{attr}_display", None)
    value = display() if callable(display) else getattr(obj, attr, "")
    if callable(value):
        value = value()
    if isinstance(value, FieldFile):
        if value:
            return format_html('<img class="thumb" src="{}" alt="">', value.url)
        return mark_safe('<span class="thumb"><i class="fa-regular fa-image"></i></span>')
    if isinstance(value, bool):
        return format_html('<span class="badge {}">{}</span>', "green" if value else "", "Yes" if value else "No")
    if isinstance(value, datetime.datetime):
        return value.strftime("%d %b %Y")
    if isinstance(value, datetime.date):
        return value.strftime("%a %d %b %Y")
    if isinstance(value, Decimal):
        return f"{value:,.2f}"
    if attr == "hex_code" and value:
        return format_html('<span class="swatch" style="background:{}"></span> {}', value, value)
    if attr == "stars":
        return format_html('<span style="color:var(--gold)">{}</span>', value)
    if attr == "status":
        return format_html('<span class="badge status-{}">{}</span>', getattr(obj, "status", ""), value)
    if value is None or value == "":
        return "—"
    text = str(value)
    return text if len(text) <= 60 else text[:57] + "…"


@register.filter
def get_attr(obj, name):
    return getattr(obj, name)
