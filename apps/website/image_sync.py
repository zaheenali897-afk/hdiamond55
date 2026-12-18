"""Automatic picture detection.

Copy your original image files (the same file names as in your original HTML) into static/images/.
The next time any page of the website is opened, each file is added to its original place:

- logo, hero, workshop and "London jewellery house" pictures
- the cards of the homepage rows (three ways to begin, what we make, ring styles, promo banners)
- the product cards of "Engagement favourites" and "Fresh from London"
- diamond shapes, metal-colour swatches, payment icons
- the products imported from your original HTML (main picture and gallery)

Safety: a picture is only put where there is no picture yet; an image you uploaded is never replaced, and
a picture you removed in the dashboard is never added back. The folder is only scanned again when its
contents change, so normal page loads cost one quick folder check.
"""
import logging
import os
import threading
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.db import IntegrityError, transaction

logger = logging.getLogger(__name__)

LOGO = "h-diamond-logo-B6GJXuLm.webp"
HOME_IMAGES = [("hero_image", "hero.avif"), ("workshop_image", "appointment-BUq7Qu0d.webp"),
               ("about_image", "craftImg-CkY35JEe.jpg")]
PAYMENT_ICONS = [("PayPal", "download (1).png"), ("American Express", "download (2).png"),
                 ("Verified by Visa", "download.png"), ("Apple Pay", "ApplePay-BC3JqMN-.jpg")]

_lock = threading.Lock()
_last_signature = None


def images_dir():
    return Path(settings.ORIGINAL_IMAGES_DIR)


def _signature():
    folder = images_dir()
    try:
        st = folder.stat()
        return (str(folder), st.st_mtime_ns, len(os.listdir(folder)))
    except OSError:
        return None


def attach_file(obj, field, filename, missing=None):
    """Put static/images/<filename> into obj.<field> if that field is empty and this exact picture was never
    added there before. Returns True when a picture was added."""
    from .models import AutoAttachedImage

    if not filename or getattr(obj, field):
        return False
    path = images_dir() / Path(filename).name  # file names only, never other folders
    if not path.is_file():
        if missing is not None:
            missing.add(filename)
        return False
    key = f"{obj._meta.label_lower}:{obj.pk}:{field}:{path.name}"[:255]
    try:
        with transaction.atomic():
            AutoAttachedImage.objects.create(key=key)
            with path.open("rb") as fh:
                getattr(obj, field).save(path.name, File(fh), save=False)
            # update() so "last edited" dates and other fields are left alone
            type(obj).objects.filter(pk=obj.pk).update(**{field: getattr(obj, field).name})
    except IntegrityError:  # added before (and maybe removed by you since): never again
        return False
    return True


def sync_site_images(missing=None):
    """Attach every available original picture to its empty place. Returns the number added."""
    from apps.products.models import DiamondShape, MetalColour

    from .models import ContentCard, HomePage, HomeProductCard, Page, PaymentIcon, SiteSettings

    added = 0
    site, home = SiteSettings.load(), HomePage.load()
    added += attach_file(site, "logo", LOGO, missing)
    for field, filename in HOME_IMAGES:
        added += attach_file(home, field, filename, missing)
    for model, field in ((ContentCard, "image"), (HomeProductCard, "image"), (DiamondShape, "image"),
                         (MetalColour, "swatch_image"), (PaymentIcon, "image")):
        for obj in model.objects.exclude(image_file=""):
            added += attach_file(obj, field, obj.image_file, missing)
    about = Page.objects.filter(slug="about").first()
    if about is not None:
        added += attach_file(about, "image", "craftImg-CkY35JEe.jpg", missing)
    added += len(sync_product_pictures(missing))
    if added:  # shape pictures just attached also become the pictures of the “Diamond Shape” attribute values
        from apps.products.models import Attribute, AttributeValue, Product
        from apps.products.shapes import sync_diamond_shapes
        sync_diamond_shapes(Attribute, AttributeValue, DiamondShape, Product)
    return added


def sync_product_pictures(missing=None):
    """Pictures for the products imported from your original HTML."""
    from apps.products.models import OriginalProductImport
    from apps.products.original_catalogue import load_catalogue
    from apps.products.original_pictures import attach_pictures

    records = list(OriginalProductImport.objects.filter(product__isnull=False))
    if not records:
        return []
    source = Path(settings.BASE_DIR) / "original-site"
    try:
        specs = {spec.key: spec for spec in load_catalogue(source)}
    except (OSError, ValueError):
        return []
    added = []
    for record in records:
        spec = specs.get(record.key)
        if spec:
            added += attach_pictures(record, spec, images_dir(), missing if missing is not None else set())
    return added


def sync_if_changed():
    """Called on page loads: re-scan static/images/ only when the folder changed."""
    global _last_signature
    signature = _signature()
    if signature is None or signature == _last_signature:
        return
    if not _lock.acquire(blocking=False):
        return
    try:
        _last_signature = signature
        sync_site_images()
    except Exception:  # a picture problem must never break the website
        logger.exception("Automatic picture detection failed")
    finally:
        _lock.release()


def reset():
    """Forget the last folder scan (used by tests)."""
    global _last_signature
    _last_signature = None
