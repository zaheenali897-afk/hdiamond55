"""
Remove the SAMPLE data that older versions of this project created automatically.

Older versions ran `setup_site --demo` on the first start, which added 5 sample customers
(…@example.com), 10 sample orders with payments, sample reviews, 2 appointments, a wishlist item and
the coupon WELCOME10 — and `setup_site` added 9 starter ring products.

    python manage.py purge_demo_data                     # DRY RUN: only lists what would be removed
    python manage.py purge_demo_data --confirm           # removes the sample customers/orders/reviews/…
    python manage.py purge_demo_data --starter-products --confirm
                                                         # ALSO removes the 9 starter products (by SKU),
                                                         # unless a real order contains them

Nothing is removed without --confirm. Run `python manage.py backup_data` first.
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.appointments.models import Appointment
from apps.orders.models import Coupon, Order
from apps.products.models import Product, Review

DEMO_DOMAIN = "@example.com"
DEMO_EMAILS = {f"{a}.{b}{DEMO_DOMAIN}" for a, b in [("sarah", "ahmed"), ("james", "walker"), ("amira", "khan"),
                                                     ("oliver", "bennett"), ("priya", "shah")]}
STARTER_SKUS = ["005-ROUND", "010-SOL", "011-HALO", "012-HHALO", "013-TRIL", "014-SIDE", "015-OVAL", "016-PEAR", "017-MARQ"]


class Command(BaseCommand):
    help = "List (or, with --confirm, delete) the sample data created by older versions."

    def add_arguments(self, parser):
        parser.add_argument("--confirm", action="store_true", help="Actually delete. Without it nothing changes.")
        parser.add_argument("--starter-products", action="store_true",
                            help="Also remove the 9 starter products created by older versions (skipped if a real order uses them).")

    def handle(self, *args, confirm=False, starter_products=False, **opts):
        User = get_user_model()
        users = User.objects.filter(email__in=DEMO_EMAILS, is_staff=False, is_superuser=False)
        orders = Order.objects.filter(email__in=DEMO_EMAILS)
        reviews = Review.objects.filter(user__in=users)
        appointments = Appointment.objects.filter(email__in=DEMO_EMAILS)
        coupons = Coupon.objects.filter(code="WELCOME10", used_count=0)
        products = Product.objects.none()
        skipped = []
        if starter_products:
            real_orders = Order.objects.exclude(email__in=DEMO_EMAILS)
            for p in Product.objects.filter(sku__in=STARTER_SKUS):
                if p.order_items.filter(order__in=real_orders).exists():
                    skipped.append(p.sku)
            # Products imported from your original HTML (e.g. 005-ROUND) are real catalogue products: never removed.
            imported = Product.objects.filter(original_import__isnull=False, sku__in=STARTER_SKUS)
            skipped += [p.sku for p in imported if p.sku not in skipped]
            products = Product.objects.filter(sku__in=STARTER_SKUS).exclude(sku__in=skipped)

        rows = [("sample customers", users), ("sample orders", orders), ("sample reviews", reviews),
                ("sample appointments", appointments), ("unused WELCOME10 coupon", coupons)]
        if starter_products:
            rows.append(("starter products", products))
        for label, qs in rows:
            self.stdout.write(f"  {qs.count():>3} {label}")
            for obj in qs[:20]:
                self.stdout.write(f"        - {obj}")
        if skipped:
            self.stdout.write(self.style.WARNING(f"  Kept (used in real orders, or imported from your original HTML): "
                                                 f"{', '.join(skipped)}"))

        if not confirm:
            self.stdout.write(self.style.WARNING("DRY RUN — nothing was deleted. Add --confirm to delete the items above."))
            return
        with transaction.atomic():
            for _, qs in [("orders", orders), ("reviews", reviews), ("appointments", appointments), ("coupons", coupons)]:
                qs.delete()
            for product in products:
                for img in product.images.all():
                    img.delete()
                product.delete()
            users.delete()
        self.stdout.write(self.style.SUCCESS("Sample data removed."))
