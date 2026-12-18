"""
Shopping cart stored in the visitor's session (works for guests and logged-in customers).

Session layout:  {"<product_id>:<colour_id>:<size_id>:<variation_id>:<stone_id>": quantity}
(older 3- and 4-part keys are still read correctly)
Prices are never stored in the session — they are always read fresh from the database,
so a price change in the dashboard is reflected immediately and can't be tampered with.
"""
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings

from apps.products.models import MetalColour, Product, ProductVariation, RingSize, StoneOption

MAX_QTY = 10
COUPON_KEY = "coupon_code"


@dataclass
class CartLine:
    key: str
    product: Product
    colour: MetalColour | None
    size: RingSize | None
    quantity: int
    variation: ProductVariation | None = None
    stone: StoneOption | None = None

    @property
    def stone_price(self):
        return self.stone.price if self.stone else Decimal("0.00")

    @property
    def unit_price(self):
        base = self.variation.current_price if self.variation else self.product.current_price
        return base + self.stone_price

    @property
    def sku(self):
        return self.variation.sku if self.variation else self.product.sku

    @property
    def line_total(self):
        return self.unit_price * self.quantity

    @property
    def image(self):
        if self.variation:
            # The chosen variation's own photo, else the first photo of its gallery, else its colour's product photo
            if self.variation.image:
                return self.variation.image
            gallery = list(self.variation.gallery_images.all())  # uses the prefetched photos
            if gallery:
                return gallery[0].image
            from apps.products.media import colour_key
            for value in self.variation.attribute_values.all():
                if value.attribute.display == "swatches":
                    img = next((i for i in self.product.images.all()
                                if i.metal_colour_id and colour_key(i.metal_colour.name) == colour_key(value.value)), None)
                    if img:
                        return img.image
        if self.colour:
            img = self.product.images.filter(metal_colour=self.colour).first()
            if img:
                return img.image
        return self.product.display_image

    @property
    def options(self):
        return " · ".join(x for x in [self.variation.label if self.variation else "", self.colour.name if self.colour else "",
                                      f"Size {self.size.name}" if self.size else self.size_note,
                                      f"Stone: {self.stone.name}" if self.stone else ""] if x)

    @property
    def size_note(self):
        """Chosen "I don't know" for a ring that comes in sizes: we confirm the size with the customer."""
        if self.size is None and self.variation is None and self.product.ring_sizes.exists():
            return "Size to be confirmed"
        return ""

    @property
    def stock_problem(self):
        if self.variation:
            v = self.variation
            if not v.is_purchasable:
                return "Not available"
            if not v.can_supply(self.quantity):
                return f"Only {v.stock_quantity} available"
            return ""
        if not self.product.can_supply(self.quantity):
            if self.product.stock_quantity == 0:
                return "Out of stock"
            return f"Only {self.product.stock_quantity} available"
        return ""


class Cart:
    def __init__(self, request):
        self.session = request.session
        self.data = self.session.get(settings.CART_SESSION_KEY, {})
        self._lines = None

    @staticmethod
    def make_key(product_id, colour_id=None, size_id=None, variation_id=None, stone_id=None):
        return f"{product_id}:{colour_id or 0}:{size_id or 0}:{variation_id or 0}:{stone_id or 0}"

    def save(self):
        self.session[settings.CART_SESSION_KEY] = self.data
        self.session.modified = True
        self._lines = None

    def add(self, product, quantity=1, colour=None, size=None, variation=None, stone=None):
        key = self.make_key(product.pk, getattr(colour, "pk", None), getattr(size, "pk", None), getattr(variation, "pk", None),
                            getattr(stone, "pk", None))
        self.data[key] = min(self.data.get(key, 0) + int(quantity), MAX_QTY)
        self.save()
        return key

    def set_quantity(self, key, quantity):
        if key not in self.data:
            return
        if quantity <= 0:
            self.remove(key)
        else:
            self.data[key] = min(int(quantity), MAX_QTY)
            self.save()

    def remove(self, key):
        if self.data.pop(key, None) is not None:
            self.save()

    def clear(self):
        self.data = {}
        self.session.pop(COUPON_KEY, None)
        self.save()

    # ---- reading --------------------------------------------------------
    @property
    def lines(self):
        if self._lines is not None:
            return self._lines
        parsed = []
        stale = []
        for key, qty in self.data.items():
            try:
                parts = [int(x) for x in key.split(":")]
                pid, cid, sid = parts[:3]
                vid = parts[3] if len(parts) > 3 else 0
                stid = parts[4] if len(parts) > 4 else 0
            except (ValueError, IndexError):
                stale.append(key)
                continue
            parsed.append((key, pid, cid, sid, vid, stid, qty))
        products = Product.objects.active().prefetch_related("images__metal_colour").in_bulk([p[1] for p in parsed])
        colours = MetalColour.objects.in_bulk([p[2] for p in parsed if p[2]])
        sizes = RingSize.objects.in_bulk([p[3] for p in parsed if p[3]])
        variations = ProductVariation.objects.filter(is_active=True).prefetch_related(
            "attribute_values__attribute", "gallery_images").in_bulk([p[4] for p in parsed if p[4]])
        stones = StoneOption.objects.filter(is_active=True).prefetch_related("products").in_bulk(
            [p[5] for p in parsed if p[5]])
        lines = []
        for key, pid, cid, sid, vid, stid, qty in parsed:
            product = products.get(pid)
            variation = variations.get(vid) if vid else None
            stone = stones.get(stid) if stid else None
            if not product or (product.is_variable and (variation is None or variation.product_id != pid)) \
                    or (variation is not None and not product.is_variable) \
                    or (stid and (stone is None or product.pk not in {p.pk for p in stone.products.all()})):
                stale.append(key)  # product/variation/stone deleted, hidden, changed or no longer offered
                continue
            lines.append(CartLine(key, product, colours.get(cid), sizes.get(sid), qty, variation, stone))
        if stale:
            for key in stale:
                self.data.pop(key, None)
            self.save()
        self._lines = lines
        return lines

    # ---- stock ----------------------------------------------------------
    def quantity_of(self, product, variation=None, exclude_key=None):
        """How many of this stock item are already in the bag (lines with a different stone or colour share stock)."""
        total = 0
        for key, qty in self.data.items():
            if key == exclude_key:
                continue
            parts = key.split(":")
            try:
                pid, vid = int(parts[0]), int(parts[3]) if len(parts) > 3 else 0
            except (ValueError, IndexError):
                continue
            if pid == product.pk and vid == (variation.pk if variation else 0):
                total += qty
        return total

    @staticmethod
    def stock_limit(product, variation=None):
        """Most units a customer can have of this item, or None when there is no stock limit (made to order)."""
        if variation is not None:
            if not variation.is_purchasable:
                return 0
            return None if variation.availability == variation.Availability.MADE_TO_ORDER else variation.stock_quantity
        return None if product.made_to_order else product.stock_quantity

    def __len__(self):
        return sum(self.data.values())

    def __bool__(self):
        return bool(self.data)

    @property
    def subtotal(self):
        return sum((line.line_total for line in self.lines), Decimal("0.00"))

    @property
    def has_stock_problems(self):
        return any(line.stock_problem for line in self.lines)

    # ---- coupon ---------------------------------------------------------
    @property
    def coupon(self):
        from apps.orders.models import Coupon

        from apps.website.models import SiteSettings

        code = self.session.get(COUPON_KEY)
        if not code or not SiteSettings.load().show_coupon_field:
            return None
        coupon = Coupon.objects.filter(code=code).first()
        if not coupon or coupon.check_valid(self.subtotal):
            return None
        return coupon

    def apply_coupon(self, code):
        """Returns an error message or None."""
        from apps.orders.models import Coupon

        coupon = Coupon.objects.filter(code=code.strip().upper()).first()
        if not coupon:
            return "That coupon code doesn't exist."
        error = coupon.check_valid(self.subtotal)
        if error:
            return error
        self.session[COUPON_KEY] = coupon.code
        self.session.modified = True
        return None

    def remove_coupon(self):
        self.session.pop(COUPON_KEY, None)
        self.session.modified = True

    @property
    def discount(self):
        coupon = self.coupon
        return coupon.discount_for(self.subtotal) if coupon else Decimal("0.00")

    @property
    def shipping(self):
        from apps.website.models import SiteSettings

        s = SiteSettings.load()
        after_discount = self.subtotal - self.discount
        if not self.lines or (s.free_shipping_over is not None and after_discount >= s.free_shipping_over):
            return Decimal("0.00")
        return s.shipping_fee

    @property
    def total(self):
        return max(self.subtotal - self.discount + self.shipping, Decimal("0.00"))
