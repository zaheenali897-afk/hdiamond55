"""
Orders, payments and coupons.

Order lines copy the product name, SKU and price at the moment of purchase, so old orders
never change when you later edit or delete a product.
Payments are separate records: an order is only "Paid" when a Payment with status
SUCCEEDED exists (for Cash on Delivery, staff mark it when the cash is received).
Card numbers are never stored: customers pay on the provider's own page (apps/payments), and only its reference is saved.
"""
import secrets
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from apps.products.models import Product, ProductVariation, TimeStampedModel

TWO_PLACES = Decimal("0.01")
NO_CENTS = frozenset("CLP HUF ISK JPY KRW TWD UGX VND XAF XOF XPF".split())  # currencies charged in whole units only


class Coupon(TimeStampedModel):
    class Kind(models.TextChoices):
        PERCENT = "percent", "Percentage (%)"
        FIXED = "fixed", "Fixed amount (£)"

    code = models.CharField(max_length=30, unique=True, help_text="Customers type this at checkout. Not case-sensitive.")
    kind = models.CharField("Discount type", max_length=10, choices=Kind.choices, default=Kind.PERCENT)
    value = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    minimum_order = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_until = models.DateTimeField(null=True, blank=True)
    usage_limit = models.PositiveIntegerField(null=True, blank=True, help_text="Leave empty for unlimited.")
    used_count = models.PositiveIntegerField(default=0, editable=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.code

    def clean(self):
        if self.kind == self.Kind.PERCENT and self.value and self.value > 100:
            raise ValidationError({"value": "A percentage discount cannot be more than 100."})
        if self.valid_from and self.valid_until and self.valid_until <= self.valid_from:
            raise ValidationError({"valid_until": "End date must be after the start date."})

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    @property
    def usage(self):
        return f"{self.used_count} / {self.usage_limit}" if self.usage_limit else str(self.used_count)

    @property
    def label(self):
        return f"{self.value.normalize():f}%" if self.kind == self.Kind.PERCENT else f"£{self.value}"

    def check_valid(self, subtotal):
        """Return an error message, or None if the coupon can be used for this subtotal."""
        now = timezone.now()
        if not self.is_active:
            return "This coupon is no longer active."
        if self.valid_from and now < self.valid_from:
            return "This coupon is not active yet."
        if self.valid_until and now > self.valid_until:
            return "This coupon has expired."
        if self.usage_limit is not None and self.used_count >= self.usage_limit:
            return "This coupon has reached its usage limit."
        if subtotal < self.minimum_order:
            return f"This coupon needs a minimum order of £{self.minimum_order}."
        return None

    def discount_for(self, subtotal):
        if self.kind == self.Kind.PERCENT:
            amount = subtotal * self.value / 100
        else:
            amount = self.value
        return min(amount, subtotal).quantize(TWO_PLACES)


def new_order_number():
    return "HD" + timezone.now().strftime("%y%m%d") + secrets.token_hex(3).upper()


class Order(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        PROCESSING = "processing", "Processing"
        SHIPPED = "shipped", "Shipped"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"

    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "Unpaid"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        REFUNDED = "refunded", "Refunded"

    number = models.CharField(max_length=20, unique=True, default=new_order_number, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    email = models.EmailField()
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=40)
    line1 = models.CharField("Address line 1", max_length=200)
    line2 = models.CharField("Address line 2", max_length=200, blank=True)
    city = models.CharField(max_length=100)
    postcode = models.CharField(max_length=20)
    country = models.CharField(max_length=60, default="United Kingdom")
    customer_note = models.TextField(blank=True)
    # Billing address (when different from the delivery address above)
    billing_same_as_shipping = models.BooleanField("Billing address same as delivery", default=True)
    billing_name = models.CharField(max_length=120, blank=True)
    billing_line1 = models.CharField("Billing address line 1", max_length=200, blank=True)
    billing_line2 = models.CharField("Billing address line 2", max_length=200, blank=True)
    billing_city = models.CharField(max_length=100, blank=True)
    billing_postcode = models.CharField(max_length=20, blank=True)
    billing_country = models.CharField(max_length=60, blank=True)

    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    shipping = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    coupon = models.ForeignKey(Coupon, null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    coupon_code = models.CharField(max_length=30, blank=True)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    payment_method = models.CharField(max_length=30, default="cod")
    payment_name = models.CharField(max_length=60, blank=True, default="", db_default="", editable=False, help_text="What the customer saw, copied when ordering.")
    payment_deadline = models.DateTimeField(null=True, blank=True, editable=False, db_index=True,
                                            help_text="An online payment has to be finished by then, or the items go back into stock.")
    payment_status = models.CharField(max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID, db_index=True)
    staff_note = models.TextField(blank=True, help_text="Private — customers never see this.")
    stock_restored = models.BooleanField(default=False, editable=False)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["created_at"])]
        permissions = [("process_refund", "Can process refunds")]

    def __str__(self):
        return f"Order {self.number}"

    @property
    def shipping_address(self):
        parts = [self.line1, self.line2, self.city, self.postcode, self.country]
        return ", ".join(p for p in parts if p)

    @property
    def billing_lines(self):
        """Billing address as a list of lines (falls back to the delivery address)."""
        if self.billing_same_as_shipping or not self.billing_line1:
            return [x for x in [self.full_name, self.line1, self.line2, f"{self.city} {self.postcode}".strip(), self.country] if x]
        return [x for x in [self.billing_name or self.full_name, self.billing_line1, self.billing_line2,
                            f"{self.billing_city} {self.billing_postcode}".strip(), self.billing_country] if x]

    @property
    def shipping_lines(self):
        return [x for x in [self.full_name, self.line1, self.line2, f"{self.city} {self.postcode}".strip(), self.country] if x]

    @property
    def payment_method_label(self):
        from .payments import get_gateway

        if self.payment_name:
            return self.payment_name
        gateway = get_gateway(self.payment_method)
        return gateway.label if gateway else self.payment_method

    @property
    def billing_code(self):
        """The two letters of the billing country."""
        from apps.payments.countries import code_for

        return code_for(self.country if self.billing_same_as_shipping else self.billing_country)

    @property
    def can_be_paid(self):
        return (self.status == self.Status.PENDING and self.payment_status in (self.PaymentStatus.UNPAID, self.PaymentStatus.FAILED))

    @property
    def is_waiting_for_payment(self):
        """Ordered with an online provider and not paid yet: the customer can pay (again)."""
        return self.can_be_paid and self.payment_deadline is not None

    @property
    def payment(self):
        """The payment that counts for the customer: the successful one, else the newest."""
        rows = sorted(self.payments.all(), key=lambda p: (p.status == Payment.Status.SUCCEEDED, p.created_at, p.pk))
        return rows[-1] if rows else None

    @property
    def charged(self):
        """“$1,520.00 USD” when the customer pays in another currency than pounds, else empty."""
        payment = self.payment
        return payment.charge_text if payment and payment.currency != "GBP" and payment.status != Payment.Status.REFUNDED else ""

    @property
    def payment_instructions(self):
        """For ways to pay that the shop handles itself, e.g. bank details."""
        payment = self.payment
        provider = payment.provider if payment and self.can_be_paid else None
        return provider.keys.get("instructions", "") if provider and not provider.is_online else ""

    @property
    def item_count(self):
        return sum(i.quantity for i in self.items.all())

    def recalculate(self):
        self.subtotal = sum((i.line_total for i in self.items.all()), Decimal("0"))
        self.total = max(self.subtotal - self.discount + self.shipping, Decimal("0"))

    def restore_stock(self):
        """Put items back into stock (cancelled or refunded orders). Runs only once per order."""
        if self.stock_restored:
            return
        touched = set()
        for item in self.items.select_related("product", "variation"):
            # Give back only what was really taken (made-to-order items sold at 0 stock took nothing).
            qty = item.quantity if item.stock_taken is None else item.stock_taken
            if not qty:
                continue
            if item.variation_id:
                ProductVariation.objects.filter(pk=item.variation_id).update(
                    stock_quantity=models.F("stock_quantity") + qty)
                touched.add(item.variation.product_id)
            elif item.product_id:
                Product.objects.filter(pk=item.product_id).update(stock_quantity=models.F("stock_quantity") + qty)
        for product in Product.objects.filter(pk__in=touched):
            product.sync_from_variations()
        self.stock_restored = True
        self.save(update_fields=["stock_restored", "updated_at"])

    def _payments_total(self, status):
        return sum((p.amount for p in self.payments.all() if p.status == status), Decimal("0"))

    @property
    def amount_paid(self):
        return self._payments_total(Payment.Status.SUCCEEDED) - self._payments_total(Payment.Status.REFUNDED)

    @property
    def refundable_amount(self):
        """What can still be refunded: money recorded as received (never more than the order total), less refunds."""
        received = min(self._payments_total(Payment.Status.SUCCEEDED), self.total)
        return max(received - self._payments_total(Payment.Status.REFUNDED), Decimal("0.00"))


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL, related_name="order_items")
    variation = models.ForeignKey(ProductVariation, null=True, blank=True, on_delete=models.SET_NULL, related_name="order_items")
    variation_label = models.CharField(max_length=250, blank=True, help_text="Chosen options, copied at purchase time.")
    product_name = models.CharField(max_length=200)
    sku = models.CharField(max_length=60)
    metal_colour = models.CharField(max_length=60, blank=True)
    ring_size = models.CharField(max_length=20, blank=True)
    stone = models.CharField("Chosen stone", max_length=200, blank=True)
    stone_price = models.DecimalField(max_digits=10, decimal_places=2, default=0,
                                      help_text="Included in the unit price.")
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(99)])
    stock_taken = models.PositiveIntegerField(
        null=True, blank=True, editable=False,
        help_text="How many units were actually taken from stock (made-to-order items may take fewer). "
                  "Empty for orders placed before this was recorded.")
    image = models.CharField(
        "Photo at purchase", max_length=255, blank=True, editable=False,
        help_text="The photo of the chosen option (e.g. the Rose Gold photo) when the order was placed.")

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.quantity} × {self.product_name}"

    @property
    def image_url(self):
        """The photo saved with the order line, else the variation's / product's current photo."""
        from django.core.files.storage import default_storage

        if self.image:
            try:
                return default_storage.url(self.image)
            except Exception:  # storage not reachable: fall back to the live photo
                pass
        for photo in ((self.variation.main_photo if self.variation_id else None),
                      (self.product.display_image if self.product_id else None)):
            if photo:
                try:
                    return photo.url
                except ValueError:
                    continue
        return ""

    @property
    def line_total(self):
        return self.unit_price * self.quantity

    @property
    def options(self):
        return " · ".join(x for x in [self.variation_label, self.metal_colour,
                                      f"Size {self.ring_size}" if self.ring_size else "",
                                      f"Stone: {self.stone}" if self.stone else ""] if x)


class Payment(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        REFUNDED = "refunded", "Refunded"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="payments")
    method = models.CharField(max_length=30)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    transaction_reference = models.CharField(max_length=120, blank=True, help_text="Gateway or receipt reference. Never a card number.")
    note = models.CharField(max_length=250, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # (db_default: the version before this one can keep adding orders while a release is running)
    # Online payments. `amount` is always in pounds; `charge_amount` is what the customer pays, in `currency`.
    provider = models.ForeignKey("payments.PaymentProvider", null=True, blank=True, editable=False, on_delete=models.SET_NULL, related_name="payments")
    token = models.CharField(max_length=40, null=True, unique=True, editable=False)
    provider_reference = models.CharField(max_length=200, blank=True, default="", db_default="", editable=False, db_index=True)
    currency = models.CharField(max_length=3, default="GBP", db_default="GBP", editable=False)
    charge_amount = models.DecimalField(max_digits=16, decimal_places=2, null=True, editable=False)
    exchange_rate = models.DecimalField(max_digits=18, decimal_places=6, null=True, editable=False)
    is_test = models.BooleanField(default=False, db_default=False, editable=False)

    class Meta:
        ordering = ["-created_at"]

    @property
    def charge_text(self):
        amount = self.charge_amount if self.charge_amount is not None else self.amount
        return f"{amount:,.{0 if amount == int(amount) and self.currency in NO_CENTS else 2}f} {self.currency}"

    @property
    def rate_plain(self):
        return f"{self.exchange_rate.normalize():f}" if self.exchange_rate else ""

    @property
    def may_be_taken(self):
        """Asked right before money is taken: this payment is still wanted."""
        return self.status == self.Status.PENDING and Order.objects.get(pk=self.order_id).can_be_paid

    def __str__(self):
        return f"{self.get_status_display()} £{self.amount} for {self.order.number}"


class OrderNote(models.Model):
    """Private, time-stamped staff notes on an order (customers never see these)."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Note on {self.order.number}"
