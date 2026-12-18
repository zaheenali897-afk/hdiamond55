from django.contrib import admin

from .models import Coupon, Order, OrderItem, Payment


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("number", "full_name", "email", "total", "status", "payment_status", "created_at")
    list_filter = ("status", "payment_status")
    search_fields = ("number", "full_name", "email")
    inlines = [OrderItemInline, PaymentInline]


admin.site.register(Coupon, list_display=("code", "kind", "value", "used_count", "is_active"))
