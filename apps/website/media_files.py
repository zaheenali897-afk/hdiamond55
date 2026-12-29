"""Every uploaded file the database refers to (all ImageField/FileField values of every model, and the pictures named in
the homepage editor's documents).

Used by `upload_media_to_storage` (copy local media/ to the bucket and verify nothing is missing), by `backup_data`
(download the files from the bucket into media.zip), and before a file is deleted: one picture can be used in several places.
"""
from django.apps import apps
from django.core.files.storage import default_storage
from django.db import models


def file_fields():
    for model in apps.get_models():
        if model._meta.proxy or not model._meta.managed:
            continue
        names = [f.name for f in model._meta.get_fields() if isinstance(f, models.FileField)]
        if names:
            yield model, names


def json_media():
    """Pictures named in the homepage editor's documents: live extras and designs, drafts and earlier versions."""
    from .homepage.documents import picture_names
    from .models import (
        FAQ,
        ContentCard,
        HomeDraft,
        HomeProductCard,
        HomeRevision,
        HomeSection,
        HomeSectionImage,
        NavLink,
        PaymentIcon,
    )
    found = set()
    for queryset in (HomeSection.objects.values_list("extras", flat=True), ContentCard.objects.values_list("extras", flat=True),
                     HomeDraft.objects.values_list("data", flat=True), HomeRevision.objects.values_list("data", flat=True),
                     *(m.objects.exclude(design={}).values_list("design", flat=True) for m in (HomeSection, ContentCard, FAQ, HomeSectionImage, HomeProductCard, NavLink, PaymentIcon))):
        for data in queryset:
            found.update(picture_names(data))
    return found


def referenced_media_names():
    """Sorted set of storage names (e.g. "products/main/ring.jpg") referenced in the database."""
    from .models import MediaAsset
    found = json_media()
    for model, names in file_fields():
        for row in model._base_manager.values_list(*names):
            found.update(str(value) for value in row if value)
    for variants in MediaAsset.objects.values_list("variants", flat=True):
        found.update(variants.values())
    return sorted(found)


def usage_count(name):
    """How many rows use this file."""
    return sum(model._base_manager.filter(**{field: name}).count() for model, names in file_fields() for field in names)


def delete_file(name, rows=0):
    """Delete a file from storage unless something still uses it. `rows`: rows that use it now but are being removed."""
    if name and usage_count(name) <= rows and name not in json_media():
        default_storage.delete(name)
