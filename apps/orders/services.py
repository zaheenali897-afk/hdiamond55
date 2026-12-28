from django.db import transaction
from django.db.models import F

from apps.products.models import Product, ProductVariation

from .models import Coupon, Order, OrderItem, OrderNote, Payment


class CheckoutError(Exception):
    pass


class RefundError(Exception):
    pass


@transaction.atomic
def record_refund(order_id, *, amount, staff, note="", reference="", reason="", restock=False):
    """The only way the dashboard records a refund. The order row is locked first, so refunds sent at the same
    time are checked one after the other and can never add up to more than the money received."""
    order = Order.objects.select_for_update().get(pk=order_id)
    available = order.refundable_amount
    if amount <= 0:
        raise RefundError("Enter an amount greater than £0.")
    if amount > available:
        if not order.payments.filter(status=Payment.Status.SUCCEEDED).exists():
            raise RefundError("No payment has been recorded for this order. Record the payment as received "
                              "(status “Succeeded”) before refunding it.")
        raise RefundError(f"You can refund up to £{available:.2f} (payments received less earlier refunds).")
    Payment.objects.create(order=order, method=order.payment_method, amount=amount, status=Payment.Status.REFUNDED,
                           note=note, transaction_reference=reference, recorded_by=staff)
    full = amount == available
    if full:
        order.payment_status = Order.PaymentStatus.REFUNDED
        order.save(update_fields=["payment_status", "updated_at"])
    restocked = restock and not order.stock_restored
    if restocked:
        order.restore_stock()
    if reason:
        OrderNote.objects.create(order=order, author=staff, text=(
            f"Refund of £{amount} recorded ({'full' if full else 'partial'}). Reason: {reason}."
            + (" Items returned to stock." if restocked else "")))


@transaction.atomic
def place_order(cart, *, user, data, payment_method, total=None):
    """Turn the cart into an Order. Checks and reduces stock safely inside one transaction.
    Only ever called from the real checkout form submitted by a customer. `total` is the total the customer has seen:
    when a price changed in the meantime, nothing is ordered."""
    lines = cart.lines
    if not lines:
        raise CheckoutError("Your bag is empty.")

    # Lock the product and variation rows so two customers can't buy the last item at the same time.
    locked = {p.pk: p for p in Product.objects.select_for_update().filter(pk__in=[l.product.pk for l in lines], is_active=True)}
    variation_ids = [l.variation.pk for l in lines if l.variation]
    locked_variations = {v.pk: v for v in ProductVariation.objects.select_for_update().filter(pk__in=variation_ids, is_active=True)}

    needed, needed_variations = {}, {}
    for line in lines:
        if line.variation:
            needed_variations[line.variation.pk] = needed_variations.get(line.variation.pk, 0) + line.quantity
        else:
            needed[line.product.pk] = needed.get(line.product.pk, 0) + line.quantity
    for line in lines:
        if line.product.pk not in locked:
            raise CheckoutError("A product in your bag is no longer available.")
    for pid, qty in needed.items():
        product = locked[pid]
        if not product.can_supply(qty):
            raise CheckoutError(f"Sorry, only {product.stock_quantity} × {product.name} left in stock.")
    for vid, qty in needed_variations.items():
        variation = locked_variations.get(vid)
        if variation is None or not variation.can_supply(qty):
            name = locked[next(l.product.pk for l in lines if l.variation and l.variation.pk == vid)].name
            if variation is None or not variation.is_purchasable:
                raise CheckoutError(f"Sorry, the option you chose for {name} is no longer available.")
            raise CheckoutError(f"Sorry, only {variation.stock_quantity} × {name} ({variation.label}) left in stock.")

    coupon = cart.coupon
    discount = cart.discount
    order = Order.objects.create(
        user=user if user and user.is_authenticated else None,
        payment_method=payment_method,
        discount=discount,
        shipping=cart.shipping,
        coupon=coupon,
        coupon_code=coupon.code if coupon else "",
        **data,
    )
    # Stock each line really takes: all of it normally; for made-to-order items only what is on the shelf.
    remaining_products = {pid: locked[pid].stock_quantity for pid in needed}
    remaining_variations = {vid: locked_variations[vid].stock_quantity for vid in needed_variations}
    for line in lines:
        product = locked[line.product.pk]
        variation = locked_variations.get(line.variation.pk) if line.variation else None
        pool, key = (remaining_variations, variation.pk) if variation else (remaining_products, product.pk)
        taken = min(line.quantity, pool[key])
        pool[key] -= taken
        OrderItem.objects.create(
            stock_taken=taken,
            order=order, product=product, variation=variation,
            variation_label=line.variation.label if variation else "",
            product_name=product.name, sku=variation.sku if variation else product.sku,
            metal_colour=line.colour.name if line.colour else "",
            ring_size=line.size.name if line.size else ("To be confirmed" if line.size_note else ""),
            stone=line.stone.name if line.stone else "", stone_price=line.stone_price,
            unit_price=line.unit_price, quantity=line.quantity,
            image=(line.image.name if line.image else "")[:255],
        )
    for pid, qty in needed.items():
        # Made-to-order products can be sold with no stock: stock never goes below zero.
        Product.objects.filter(pk=pid).update(stock_quantity=max(locked[pid].stock_quantity - qty, 0))
    for vid, qty in needed_variations.items():
        variation = locked_variations[vid]
        # Made-to-order variations can be sold with no stock: stock never goes below zero.
        ProductVariation.objects.filter(pk=vid).update(stock_quantity=max(variation.stock_quantity - qty, 0))
    for product in {locked_variations[vid].product for vid in needed_variations}:
        product.sync_from_variations()
    if coupon:
        Coupon.objects.filter(pk=coupon.pk).update(used_count=F("used_count") + 1)
    order.recalculate()
    if total is not None and order.total != total:
        raise CheckoutError("A price in your bag has just changed. Please check your bag and order again.")
    order.save()
    return order
