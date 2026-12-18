"""Every uploaded file the database refers to (all ImageField/FileField values of every model).

Used by `upload_media_to_storage` (copy local media/ to the bucket and verify nothing is missing) and by
`backup_data` (download the files from the bucket into media.zip).
"""
from django.apps import apps
from django.db import models


def file_fields():
    for model in apps.get_models():
        if model._meta.proxy or not model._meta.managed:
            continue
        names = [f.name for f in model._meta.get_fields() if isinstance(f, models.FileField)]
        if names:
            yield model, names


def referenced_media_names():
    """Sorted set of storage names (e.g. "products/main/ring.jpg") referenced in the database."""
    found = set()
    for model, names in file_fields():
        for row in model._base_manager.values_list(*names):
            found.update(str(value) for value in row if value)
    return sorted(found)
