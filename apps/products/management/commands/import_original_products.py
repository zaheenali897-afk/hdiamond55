"""
Import the products shown in your ORIGINAL index.html / singleproduct.html (folder original-site/) into the shop.

    python manage.py import_original_products            # import (safe to run again)
    python manage.py import_original_products --dry-run  # only show what would happen

Safety rules:
- Only the products found in your original HTML are imported. Nothing is invented. Values the HTML doesn't
  give are left empty for you to fill in from the dashboard.
- Never a duplicate: a product is skipped if it was imported before, or if a product with the same SKU or
  name already exists (for example one you created yourself). Existing products are never changed or deleted.
- Never overwrites your edits: once you've edited an imported product, the import leaves it alone.
- A product you deleted after importing is NOT brought back.
- Pictures: copied from static/images/ (where your original image files go). Missing files are listed.
  Pictures copied there later are added automatically when the website next loads a page (or run this
  command again). Only empty places are filled: a main picture only if the product has none, gallery
  pictures only if you haven't arranged the gallery yourself. A picture you removed is never added back.
- It never creates customers, orders, payments, reviews or appointments.
"""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.products.models import (
    Category, DiamondShape, MetalColour, OriginalProductImport, Product, RingSize,
)
from apps.products.original_catalogue import load_catalogue
from apps.products.original_pictures import attach_pictures

SOURCE = Path(settings.BASE_DIR) / "original-site"
IMAGES = Path(settings.ORIGINAL_IMAGES_DIR)


class Command(BaseCommand):
    help = "Import the products from your original HTML (safe to run again; never duplicates or overwrites)."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Show what would happen; change nothing.")
        parser.add_argument("--source", default=str(SOURCE), help="Folder with index.html and singleproduct.html.")
        parser.add_argument("--images", default=str(IMAGES), help="Folder with the original image files.")

    def handle(self, *args, dry_run=False, source=SOURCE, images=IMAGES, **opts):
        source, self.images = Path(source), Path(images)
        if not (source / "index.html").exists() or not (source / "singleproduct.html").exists():
            raise CommandError(f"index.html and singleproduct.html not found in {source}")
        catalogue = load_catalogue(source)
        self.report = {"created": [], "images": [], "skipped": [], "missing": set()}
        with transaction.atomic():
            for spec in catalogue:
                self.import_one(spec)
            # the imported products' shapes become values of the “Diamond Shape” attribute
            from apps.products.models import Attribute, AttributeValue, DiamondShape
            from apps.products.shapes import sync_diamond_shapes
            sync_diamond_shapes(Attribute, AttributeValue, DiamondShape, Product)
            if dry_run:
                transaction.set_rollback(True)
        self.print_report(catalogue, dry_run)
        return None

    # ------------------------------------------------------------------ one product
    def import_one(self, spec):
        record = OriginalProductImport.objects.filter(key=spec.key).select_related("product").first()
        if record:
            if record.product is None:
                self.report["skipped"].append((spec.name, "deleted after a previous import, so not recreated"))
                return
            added = self.attach_images(record.product, record, spec)
            if added:
                self.report["images"].append((spec.name, added))
            elif record.product_was_edited:
                self.report["skipped"].append((spec.name, "edited in the dashboard since the import, so left as it is"))
            else:
                self.report["skipped"].append((spec.name, "already imported"))
            return
        clash = (Product.objects.filter(sku__iexact=spec.sku).first()
                 or Product.objects.filter(name__iexact=spec.name).first())
        if clash:
            self.report["skipped"].append((spec.name, f"a product already exists ({clash.name}, SKU {clash.sku}), "
                                                      "so it was not touched"))
            return
        product = self.create_product(spec)
        record = OriginalProductImport.objects.create(key=spec.key, sku=spec.sku, product=product)
        added = self.attach_images(product, record, spec)
        self.report["created"].append((spec, added))

    def lookup(self, model, name, **defaults):
        if not name:
            return None
        obj = model.objects.filter(name__iexact=name).first()
        return obj or model.objects.create(name=name, **defaults)

    def create_product(self, spec):
        category = (Category.objects.filter(name__iexact=spec.category, parent__isnull=True).first()
                    or Category.objects.create(name=spec.category, show_in_menu=True))
        product = Product(
            name=spec.name, sku=spec.sku, category=category, product_type=Product.ProductType.SIMPLE,
            short_description=spec.short_description[:300], description=spec.description,
            regular_price=spec.price, price_prefix=spec.price_prefix,
            delivery_time=spec.delivery_time,  # empty when the HTML doesn't say
            diamond_shape=self.lookup(DiamondShape, spec.diamond_shape),
            # The HTML gives no stock count. The original site describes its rings as made to order,
            # so they can be ordered; set a stock count or untick "Made to order" in the dashboard.
            stock_quantity=0, made_to_order=True,
            is_active=True, is_featured=spec.is_featured, is_new_arrival=spec.is_new_arrival,
        )
        product.full_clean(exclude=["slug"])
        product.save()
        colours = [self.lookup(MetalColour, c) for c in spec.metal_colours]
        product.metal_colours.set(colours)
        if spec.default_colour:
            product.default_colour = self.lookup(MetalColour, spec.default_colour)
        sizes = []
        for n, name in enumerate(spec.ring_sizes):
            size = RingSize.objects.filter(name__iexact=name).first() or RingSize.objects.create(name=name, sort_order=n)
            sizes.append(size)
        product.ring_sizes.set(sizes)
        product.save()
        return product

    # ------------------------------------------------------------------ pictures
    def attach_images(self, product, record, spec):
        return attach_pictures(record, spec, self.images, self.report["missing"])

    # ------------------------------------------------------------------ report
    def print_report(self, catalogue, dry_run):
        w = self.stdout.write
        w(f"\nFound {len(catalogue)} product(s) in your original HTML "
          f"({sum(p.card_count for p in catalogue)} product cards; repeated cards are the same product).\n")
        for spec, added in self.report["created"]:
            w(self.style.SUCCESS(f"  CREATED  {spec.name}  (SKU {spec.sku}, {spec.price_prefix} £{spec.price:,})"))
            w(f"           metals: {', '.join(spec.metal_colours) or '—'} · sizes: {', '.join(spec.ring_sizes) or '—'}"
              f" · shape: {spec.diamond_shape or '—'} · pictures attached: {len(added)}")
            for note in spec.notes:
                w(f"           note: {note}")
        for name, added in self.report["images"]:
            w(self.style.SUCCESS(f"  UPDATED  {name}: added {len(added)} picture(s) that were missing before"))
        for name, why in self.report["skipped"]:
            w(self.style.WARNING(f"  SKIPPED  {name}: {why}"))
        w(f"\nCreated {len(self.report['created'])}, updated {len(self.report['images'])}, "
          f"skipped {len(self.report['skipped'])}.")
        if self.report["missing"]:
            w(self.style.WARNING(
                f"\n{len(self.report['missing'])} picture file(s) not found in {self.images}:\n  "
                + "\n  ".join(sorted(self.report["missing"]))
                + "\nCopy your original image files there and run this command again to attach them."))
        if dry_run:
            w(self.style.WARNING("\nDRY RUN — nothing was saved."))
