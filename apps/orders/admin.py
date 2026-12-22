from decimal import Decimal

from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms import BaseInlineFormSet

from .models import Coupon, Order, OrderItem, Payment


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


class PaymentFormSet(BaseInlineFormSet):
    """The same refund limit as the dashboard: refunds can't add up to more than the money recorded as received."""

    @staticmethod
    def _excess(rows, total):
        """How far refunds are over the limit (0 = fine). rows: (status, amount)."""
        received = sum((a for s, a in rows if s == Payment.Status.SUCCEEDED), Decimal("0"))
        refunded = sum((a for s, a in rows if s == Payment.Status.REFUNDED), Decimal("0"))
        return max(refunded - min(received, total), Decimal("0"))

    def clean(self):
        super().clean()
        changed = [f for f in self.forms if f.has_changed() or f in self.deleted_forms]
        if any(self.errors) or not changed:
            return
        rows, old_total = {}, self.instance.total
        if self.instance.pk:
            # Lock the order (the admin saves in one transaction) and read the payments again: another refund may
            # have been recorded since this page was opened.
            old_total = Order.objects.select_for_update().get(pk=self.instance.pk).total
            rows = {pk: (status, amount) for pk, status, amount in
                    Payment.objects.filter(order=self.instance).values_list("pk", "status", "amount")}
        before = self._excess(rows.values(), old_total)
        for i, form in enumerate(changed):
            key = form.instance.pk or f"new-{i}"
            if form in self.deleted_forms:
                rows.pop(key, None)
                continue
            status, amount = form.cleaned_data["status"], form.cleaned_data["amount"]
            if status == Payment.Status.REFUNDED and amount <= 0:
                raise ValidationError("A refund must be more than £0.")
            rows[key] = (status, amount)
        after = self._excess(rows.values(), self.instance.total)
        if after > before:  # an old order that is already over the limit can still be edited, but not made worse
            raise ValidationError("Refunds can't be more than the payments recorded as received for this order "
                                  "(nor more than the order total).")


class PaymentInline(admin.TabularInline):
    model = Payment
    formset = PaymentFormSet
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("number", "full_name", "email", "total", "status", "payment_status", "created_at")
    list_filter = ("status", "payment_status")
    search_fields = ("number", "full_name", "email")
    inlines = [OrderItemInline, PaymentInline]


admin.site.register(Coupon, list_display=("code", "kind", "value", "used_count", "is_active"))
