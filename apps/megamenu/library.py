"""Pictures and icons that come with the website and can be chosen in the dashboard without uploading anything."""
import re
from functools import lru_cache

from django.conf import settings
from django.core.exceptions import ValidationError
from django.templatetags.static import static

SHAPE_FILES = {
    "Round": "round-DOH6jLY6.avif", "Cushion": "cushion-BmMf6nKG.avif", "Pear": "pear-BSXEHcJh.avif",
    "Radiant": "radiant-u9IkdX02.avif", "Marquise": "marquise-ByCOzXsJ.avif", "Princess": "princess-DBlY3MEg.avif",
    "Emerald": "emarald-Dumfj-50.avif", "Oval": "oval-CKxhBbmx.avif", "Asscher": "assher-DaKihMrb.avif",
    "Heart": "heart-BjYDuJQn.avif",
}
PHOTOS = {"images/craftImg-CkY35JEe.jpg": "Photo: setting a diamond ring",
          "images/EngagementRings-DAiNypbU.jpg": "Photo: gold rings", "images/section1-Dwb_nXRA.jpg": "Photo: ring and tweezers",
          "images/earings-C_ntDQOL.jpg": "Photo: earrings", "images/pendant-BZu2gO-9.jpg": "Photo: pendant",
          "images/rings-u3EETvOH.jpg": "Photo: ring on hand"}
GROUPS = {"gem": "Gemstone", "colour": "Gemstone colour", "diamond": "Coloured diamond"}


@lru_cache(maxsize=1)
def pictures():
    """{file in static/: name shown in the dashboard}"""
    found = {f"images/{name}": f"Diamond shape: {label}" for label, name in SHAPE_FILES.items()}
    folder = settings.BASE_DIR / "static" / "megamenu"
    for path in sorted(folder.glob("*.webp")) if folder.is_dir() else []:
        group, _, name = path.stem.partition("-")
        if group in GROUPS:
            found[f"megamenu/{path.name}"] = f"{GROUPS[group]}: {name.replace('-', ' ').capitalize()}"
    return {**found, **PHOTOS}


def picture_choices():
    return [("", "— none —")] + sorted(pictures().items(), key=lambda kv: kv[1])


def validate_picture(name):
    """Only plain file names inside static/images/ or static/megamenu/ (never another folder)."""
    if not re.fullmatch(r"(images|megamenu)/[\w(). -]+\.(avif|webp|jpe?g|png)", name or "") or ".." in name:
        raise ValidationError("Choose one of the pictures in the list.")


def picture_url(name):
    try:
        return static(name) if name else ""
    except ValueError:  # hashed static files (other hosts): a file that no longer exists shows no picture
        return ""
