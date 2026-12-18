"""Test runner that keeps tests away from your real data.

- Uploaded files go to a temporary folder (deleted afterwards), never into media/ and never into the
  S3/R2 bucket, even when MEDIA_STORAGE=s3 is set in .env.
- Static files use plain storage, so tests don't need `collectstatic`.
"""
import os
import shutil
import tempfile

from django.conf import settings
from django.test.runner import DiscoverRunner
from django.test.utils import override_settings


class SafeTestRunner(DiscoverRunner):
    def setup_test_environment(self, **kwargs):
        self._media_dir = tempfile.mkdtemp(prefix="hd-test-media-root-")
        # Parallel test workers started with "spawn" (Windows/macOS) re-read settings: tell them too.
        os.environ["HD_TEST_MEDIA_ROOT"] = self._media_dir
        storages = {**settings.STORAGES,
                    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}
        self._override = override_settings(MEDIA_ROOT=self._media_dir, STORAGES=storages, SECURE_SSL_REDIRECT=False)
        self._override.enable()
        super().setup_test_environment(**kwargs)

    def teardown_test_environment(self, **kwargs):
        super().teardown_test_environment(**kwargs)
        self._override.disable()
        os.environ.pop("HD_TEST_MEDIA_ROOT", None)
        shutil.rmtree(self._media_dir, ignore_errors=True)
