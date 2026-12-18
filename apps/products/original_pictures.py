"""Adds the pictures named in your original HTML to the products imported from it.

Rules (shared by `import_original_products` and the automatic picture detection):
- A picture file is only ever added once per product. One you remove in the dashboard is never added back.
- The main picture is only added when the product has none.
- Gallery pictures are added to products you haven't edited, or to edited products that have no gallery yet,
  so photos you arranged yourself are never mixed with the original ones.
- Nothing else on the product is changed.
"""
from django.core.files import File
from django.db import transaction

from .models import OriginalProductImport, Product, ProductImage


def attach_pictures(record, spec, images_dir, missing):
    """Attach the available pictures of `spec` to record.product. Returns the file names added."""
    with transaction.atomic():
        record = OriginalProductImport.objects.select_for_update().get(pk=record.pk)
        product = record.product
        if product is None:
            return []
        edited = record.product_was_edited
        done, added = set(record.attached_files), []

        def available(filename, slot):
            if not filename or f"{slot}:{filename}" in done:
                return None
            path = images_dir / filename
            if not path.is_file():
                missing.add(filename)
                return None
            return path

        path = available(spec.main_image, "main")
        if path and not product.main_image:
            with path.open("rb") as fh:
                product.main_image.save(path.name, File(fh), save=False)
            # update() keeps "last edited" unchanged, so your own edits are still recognised as yours
            Product.objects.filter(pk=product.pk).update(main_image=product.main_image.name)
            done.add(f"main:{spec.main_image}")
            added.append(spec.main_image)
        gallery_allowed = not edited or not product.images.exists()
        for order, filename in enumerate(spec.gallery):
            path = available(filename, "gallery") if gallery_allowed else None
            if not path:
                continue
            with path.open("rb") as fh:
                img = ProductImage(product=product, sort_order=order, alt_text=f"{product.name} — picture {order + 1}")
                img.image.save(path.name, File(fh), save=False)
                img.save()
            done.add(f"gallery:{filename}")
            added.append(filename)
        if added or not record.last_synced_at:
            record.attached_files = sorted(done)
            if not edited:
                product.refresh_from_db(fields=["updated_at"])
                record.last_synced_at = product.updated_at
            record.save(update_fields=["attached_files", "last_synced_at"])
        return added
