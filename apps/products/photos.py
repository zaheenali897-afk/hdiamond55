"""Photos sent with a review: saved again without the hidden data of the camera (GPS position, phone, time)."""
import io
import uuid

from django import forms
from django.core.files.base import ContentFile
from PIL import Image, ImageOps

MAX_PIXELS = 50_000_000
LONGEST_SIDE = 3000
FORMATS = {"JPEG": "jpg", "MPO": "jpg", "PNG": "png", "WEBP": "webp"}  # MPO: a JPEG as many phones make it


def without_hidden_data(photo):
    """A new file with only the picture, the right way up. The new name can't be guessed from the original one."""
    try:
        photo.seek(0)
        with Image.open(photo) as original:
            if original.format not in FORMATS:
                raise forms.ValidationError("Please upload a JPG, PNG or WebP photo.")
            if original.width * original.height > MAX_PIXELS:
                raise forms.ValidationError("This photo is too large. Please send a smaller one.")
            extension = FORMATS[original.format]
            profile = original.info.get("icc_profile")  # colours only; without it some photos look dull
            if extension == "jpg":
                original.draft(None, (LONGEST_SIDE, LONGEST_SIDE))
            picture = ImageOps.exif_transpose(original)
            picture.thumbnail((LONGEST_SIDE, LONGEST_SIDE), Image.Resampling.LANCZOS)
            clear = extension != "jpg" and (picture.mode in ("RGBA", "LA", "PA") or "transparency" in picture.info)
            if picture.mode not in ("RGB", "RGBA"):
                profile = profile if picture.mode != "CMYK" else None
                picture = picture.convert("RGBA" if clear else "RGB")
            clean = Image.new(picture.mode, picture.size)  # nothing but the pixels is carried over
            clean.paste(picture)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise forms.ValidationError("This photo could not be read. Please send another one.") from None
    data = io.BytesIO()
    options = {} if extension == "png" else {"quality": 90}
    clean.save(data, "JPEG" if extension == "jpg" else extension.upper(), icc_profile=profile, **options)
    return ContentFile(data.getvalue(), name=f"{uuid.uuid4().hex}.{extension}")
