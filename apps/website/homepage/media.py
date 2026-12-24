"""The picture library of the homepage editor: upload, smaller copies, and what is in use."""
import io
from pathlib import PurePosixPath

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import models
from django.forms import ImageField
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from apps.products.models import validate_image_size

from ..media_files import file_fields, json_media, usage_count
from ..models import MediaAsset

WIDTHS = (480, 828, 1280, 1920)
FORMATS = {"JPEG", "PNG", "WEBP", "AVIF", "GIF"}
MAX_PIXELS = 50_000_000


def _open(file):
    file.seek(0)
    picture = Image.open(file)
    if picture.width * picture.height > MAX_PIXELS:
        raise ValidationError("This picture is too large. Please make it at most 8000 pixels wide.")
    return picture


def make_copies(asset):
    """WebP copies for smaller screens. A picture that can't be read or that moves keeps only its original."""
    try:
        with asset.file.open("rb") as file:
            picture = _open(file)
            if getattr(picture, "is_animated", False):
                return
            picture.draft("RGB", (WIDTHS[-1], WIDTHS[-1]))
            picture = ImageOps.exif_transpose(picture)
            picture = picture.convert("RGBA" if picture.mode in ("RGBA", "LA", "PA") or "transparency" in picture.info else "RGB")
    except (OSError, ValueError, SyntaxError, ValidationError):
        return
    path, copies = PurePosixPath(asset.file.name), {}
    for width in [w for w in WIDTHS if w < asset.width] + ([asset.width] if asset.width <= WIDTHS[-1] else []):
        copy = picture.resize((width, max(1, round(picture.height * width / picture.width))), Image.Resampling.LANCZOS)
        data = io.BytesIO()
        copy.save(data, "WEBP", quality=82, method=4)
        copies[str(width)] = default_storage.save(f"library/copies/{path.stem[:50]}-{width}.webp", ContentFile(data.getvalue()))
    asset.variants = copies
    asset.save(update_fields=["variants"])


def _measure(asset):
    try:
        with asset.file.open("rb") as file:
            with Image.open(file) as picture:
                width, height = picture.size
                if picture.getexif().get(0x0112) in (5, 6, 7, 8):  # a photo on its side
                    width, height = height, width
                asset.width, asset.height = width, height
    except (OSError, ValueError, SyntaxError):
        pass


def add_upload(upload):
    """Check an uploaded file and put it in the library. Raises ValidationError with a message for the owner."""
    if upload is None:
        raise ValidationError("Choose a picture first.")
    file = ImageField().clean(upload)  # a real picture, whatever its name says
    validate_image_size(file)
    picture = _open(file)
    if picture.format not in FORMATS:
        raise ValidationError("Use a JPG, PNG, WebP, AVIF or GIF picture.")
    file.seek(0)
    asset = MediaAsset(name=str(upload.name)[:150])
    asset.file.save(upload.name, file, save=False)
    _measure(asset)
    asset.save()
    make_copies(asset)
    return asset


def adopt(name):
    """Put a picture that the website already uses in the library (the same file, nothing is copied or moved)."""
    if asset := MediaAsset.objects.filter(file=name).first():
        return asset
    if not name or name not in website_pictures():
        raise ValidationError("This picture is not on the website any more.")
    asset = MediaAsset(file=name, name=PurePosixPath(name).name[:150])
    _measure(asset)
    asset.save()
    make_copies(asset)
    return asset


def cut_out(name):
    """A copy of a picture whose white background is see-through, as a new library picture. The original isn't touched.
    Only white that touches the edge of the picture goes, so a white stone inside a ring stays."""
    if not MediaAsset.objects.filter(file=name).exists() and name not in website_pictures():
        raise ValidationError("This picture is not on the website any more.")
    try:
        with default_storage.open(name, "rb") as file:
            picture = ImageOps.exif_transpose(_open(file))
            picture.thumbnail((WIDTHS[-1], WIDTHS[-1]), Image.Resampling.LANCZOS)
            picture = picture.convert("RGBA")
    except (OSError, ValueError, SyntaxError):
        raise ValidationError("This picture could not be read.") from None
    red, green, blue, alpha = picture.split()
    darkest = ImageChops.darker(ImageChops.darker(red, green), blue)
    # Which light areas are connected to the edge: found on a small copy, with a white frame that joins them.
    small = darkest.copy()
    small.thumbnail((400, 400))
    light = ImageOps.expand(small.point(lambda v: 255 if v >= 236 else 0), 1, 255)
    ImageDraw.floodfill(light, (0, 0), 128)
    outside = light.crop((1, 1, light.width - 1, light.height - 1)).point(lambda v: 255 if v == 128 else 0)
    if outside.histogram()[255] < outside.width * outside.height * 0.02:
        raise ValidationError("This picture has no white background around it.")
    outside = outside.filter(ImageFilter.MaxFilter(5)).resize(picture.size, Image.Resampling.BILINEAR).point(lambda v: 255 if v >= 128 else 0)
    faded = darkest.point(lambda v: 255 if v <= 232 else 0 if v >= 250 else round((250 - v) / 18 * 255))  # soft edges
    picture.putalpha(ImageChops.darker(alpha, Image.composite(faded, Image.new("L", picture.size, 255), outside)))
    data = io.BytesIO()
    picture.save(data, "WEBP", quality=90, method=4)
    stem = PurePosixPath(name).stem[:60]
    asset = MediaAsset(name=f"{stem} (no background)"[:150])
    asset.file.save(f"{stem}-cutout.webp", ContentFile(data.getvalue()), save=False)
    _measure(asset)
    asset.save()
    make_copies(asset)
    return asset


def website_pictures():
    """Names of the pictures the website uses (products, cards, pages …) that aren't in the library yet.
    Customers' review photos and files that are no pictures are left out."""
    names = set()
    for model, fields in file_fields():
        if model._meta.label in ("website.MediaAsset", "products.Review"):
            continue
        for field in fields:
            if isinstance(model._meta.get_field(field), models.ImageField):
                names.update(n for n in model._base_manager.exclude(**{field: ""}).values_list(field, flat=True) if n)
    return names - set(MediaAsset.objects.values_list("file", flat=True))


def info(asset):
    copies = asset.variants or {}
    small = copies[min(copies, key=int)] if copies else asset.file.name
    return {"name": asset.file.name, "title": asset.name, "url": asset.file.url, "thumb": default_storage.url(small),
            "width": asset.width, "height": asset.height, "id": asset.pk}


def remove(asset):
    """Delete a library picture that nothing uses. Returns False when something still does."""
    if usage_count(asset.file.name) > 1 or asset.file.name in json_media():  # 1 = the library's own row
        return False
    names = [asset.file.name, *(asset.variants or {}).values()]
    asset.delete()
    for name in names:
        default_storage.delete(name)
    return True
