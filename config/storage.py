"""
Static files for production: compressed + cache-busted (WhiteNoise), but tolerant of url() references in CSS
that point to files which don't exist.

Why: the original style.css (kept byte-for-byte unchanged) contains url('hero.avif') relative to the CSS folder,
where no such file exists (the hero picture lives in static/images/ and original-overrides.css points there).
The standard storage stops `collectstatic` with an error on such a reference; this one leaves it unchanged and
logs a warning, so deployment works without editing the original CSS.
"""
import logging
import os

from django.contrib.staticfiles import finders
from django.contrib.staticfiles.storage import StaticFilesStorage
from whitenoise.storage import CompressedManifestStaticFilesStorage

log = logging.getLogger(__name__)


class ForgivingManifestStaticFilesStorage(CompressedManifestStaticFilesStorage):
    """Known, harmless cases: the original style.css/style2.css references above, and Font Awesome's .ttf
    fallbacks (only the .woff2 fonts are shipped; every current browser uses .woff2). Each is logged once."""

    _reported = set()
    # A template that names a static file missing from the build gets its plain URL (one broken asset, 404)
    # instead of a ValueError that would turn the whole page into a 500 error.
    manifest_strict = False

    def url_converter(self, name, hashed_files, template=None):
        convert = super().url_converter(name, hashed_files, template)

        def safe_convert(matchobj):
            try:
                return convert(matchobj)
            except ValueError:
                key = (name, matchobj.groupdict().get("url"))
                if key not in self._reported:
                    self._reported.add(key)
                    log.warning("Static file referenced in %s not found; reference left unchanged: %s", *key)
                return matchobj.groupdict().get("matched", matchobj.group(0))

        return safe_convert


class DevVersionedStaticFilesStorage(StaticFilesStorage):
    """Development (DEBUG on): adds ?v=<last change time> to every static URL, so the browser always fetches a
    stylesheet or script again after it changes instead of reusing an old cached copy."""

    def url(self, name):
        url = super().url(name)
        path = finders.find(name)
        if path and not isinstance(path, (list, tuple)):
            try:
                return f"{url}?v={int(os.path.getmtime(path))}"
            except OSError:
                pass
        return url
