import io
from decimal import Decimal
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from apps.products.models import Category, MetalColour, Product



def make_image(name="test.jpg", colour=(200, 160, 90), size=(60, 60)):
    buf = io.BytesIO()
    Image.new("RGB", size, colour).save(buf, format="JPEG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


class MediaTestMixin:
    """Stores uploaded test files in a temporary folder that is removed afterwards.
    Each test class gets its own folder, so parallel test runs (`test --parallel`) never delete each other's files."""

    @classmethod
    def setUpClass(cls):
        cls._media_dir = tempfile.mkdtemp(prefix="hd-test-media-")
        cls._media = override_settings(MEDIA_ROOT=cls._media_dir)
        cls._media.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._media.disable()
        shutil.rmtree(cls._media_dir, ignore_errors=True)


def make_catalogue():
    cat = Category.objects.create(name="Engagement Rings")
    yellow = MetalColour.objects.create(name="18K Yellow Gold", hex_code="#D4AF37", sort_order=0)
    rose = MetalColour.objects.create(name="18K Rose Gold", hex_code="#E0A899", sort_order=1)
    product = Product.objects.create(
        name="Amelina Solitaire Engagement Ring", sku="005-round", category=cat,
        regular_price=Decimal("1195.00"), stock_quantity=4, default_colour=yellow,
    )
    product.metal_colours.set([yellow, rose])
    return cat, yellow, rose, product
