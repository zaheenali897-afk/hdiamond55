"""Every provider is one module here with a Gateway class. All modules are found automatically: a new integration is one
new file, and checkout, the dashboard, return pages and webhooks need no change."""
import importlib
import pkgutil

from .base import Gateway

_all = {}


def every():
    if not _all:
        for module in pkgutil.iter_modules(__path__):
            if module.name not in ("base", "planned"):
                for thing in vars(importlib.import_module(f"{__name__}.{module.name}")).values():
                    if isinstance(thing, type) and issubclass(thing, Gateway) and thing.key and thing.__module__.endswith(module.name):
                        _all[thing.key] = thing()
    return sorted(_all.values(), key=lambda g: (g.order, g.label))


def get(key):
    return next((g for g in every() if g.key == key), None)
