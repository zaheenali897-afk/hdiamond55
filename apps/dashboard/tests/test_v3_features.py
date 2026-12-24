"""Tests for the v3 additions: review photos, variation descriptions, featured gallery image and reordering,
CSS reset and the separate checkout/wishlist CSS, editable sign-in/register/wishlist texts, original files kept
unchanged, and the dashboard confirmation dialog / loading state."""
import hashlib
import importlib
import os
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from apps.orders.models import Order
from apps.products.models import Product, ProductImage, Review
from apps.products.tests.helpers import MediaTestMixin, make_image
from apps.website.models import CustomStyle, CustomStyleRevision, SystemPage

from .test_upgrade_features import VariationMixin

User = get_user_model()
STATIC = os.path.join(settings.BASE_DIR, "static")

# SHA-256 of the original files supplied by the owner. They must never change.
ORIGINAL_FILES = {
    "css/style.css": "25ad8df7b54c2a5742b1a739a183d6b737a53098ff6175fc784eaa94e0266692",  # with the owner's .blogs-box side padding (24 Dec 2026)
    "css/style2.css": "e717962101146c357a1ed7167a03d7ede58b52b15f282b00be340ead4e689764",
    "js/file.js": "3c86e522efa6f0578551331093f4e4cf289d0ba9de534b09c0db6eb368367116",
}


class OriginalFilesTests(TestCase):
    def test_original_css_and_js_are_byte_for_byte_unchanged(self):
        for path, expected in ORIGINAL_FILES.items():
            with open(os.path.join(STATIC, path), "rb") as fh:
                # The originals have Windows line endings (CRLF); Git may store them as LF. Only that is ignored.
                content = fh.read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            self.assertEqual(hashlib.sha256(content).hexdigest(), expected, path)

    def test_pages_load_originals_then_overrides_and_local_gsap(self):
        html = self.client.get("/").content.decode()
        self.assertLess(html.index("css/style.css"), html.index("css/original-overrides.css"))
        self.assertLess(html.index("css/original-overrides.css"), html.index("css/responsive.css"))
        self.assertIn("vendor/gsap/gsap.min.js", html)
        self.assertIn("vendor/gsap/ScrollTrigger.min.js", html)
        self.assertLess(html.index("js/file.js"), html.index("js/animation-fixes.js"))
        self.assertNotIn("cdnjs.cloudflare.com/ajax/libs/gsap", html)
        for f in ["vendor/gsap/gsap.min.js", "vendor/gsap/ScrollTrigger.min.js", "js/animation-fixes.js",
                  "css/original-overrides.css", "css/responsive.css"]:
            self.assertTrue(os.path.exists(os.path.join(STATIC, f)), f)

    def test_responsive_css_never_touches_desktop(self):
        """Every rule in responsive.css must sit inside a max-width media query."""
        import re
        with open(os.path.join(STATIC, "css/responsive.css")) as fh:
            css = re.sub(r"/\*.*?\*/", "", fh.read(), flags=re.S)
        outside, i = [], 0
        while i < len(css):
            if css.startswith("@media", i):
                brace = css.index("{", i)
                self.assertIn("max-width", css[i:brace])
                depth, i = 1, brace + 1
                while depth:
                    depth += {"{": 1, "}": -1}.get(css[i], 0)
                    i += 1
            else:
                outside.append(css[i])
                i += 1
        self.assertEqual("".join(outside).strip(), "")


class ReviewPhotoTests(MediaTestMixin, TestCase):
    def setUp(self):
        from apps.products.models import Category

        self.product = Product.objects.create(name="Band", sku="BAND-1", category=Category.objects.create(name="Bands"),
                                              regular_price=Decimal("500"), stock_quantity=3)
        self.url = reverse("products:add_review", args=[self.product.slug])
        self.data = {"name": "Anna", "email": "anna@test.com", "rating": 5, "title": "Lovely band",
                     "body": "Exactly as pictured and beautifully made."}

    def test_photo_saved_pending_hidden_then_shown_after_approval(self):
        self.client.post(self.url, {**self.data, "photo": make_image("ring.jpg")})
        review = Review.objects.get()
        self.assertTrue(review.photo.name.startswith("reviews/"))
        self.assertEqual(review.status, Review.Status.PENDING)
        page = self.client.get(self.product.get_absolute_url()).content.decode()
        self.assertNotIn(review.photo.url, page)
        # the dashboard shows it to staff
        self.client.force_login(User.objects.create_superuser("o@test.com", "o@test.com", "Owner-Pass-12345"))
        self.assertContains(self.client.get(reverse("dashboard:review_list")), "Photo attached")
        self.assertContains(self.client.get(reverse("dashboard:review_edit", args=[review.pk])), review.photo.url)
        self.client.post(reverse("dashboard:review_status", args=[review.pk, "approved"]))
        self.client.logout()
        self.assertContains(self.client.get(self.product.get_absolute_url()), review.photo.url)

    def test_non_image_photo_rejected(self):
        bad = SimpleUploadedFile("virus.jpg", b"not really an image", content_type="image/jpeg")
        self.client.post(self.url, {**self.data, "photo": bad})
        self.assertEqual(Review.objects.count(), 0)

    def test_photo_is_optional_and_file_removed_with_review(self):
        self.client.post(self.url, self.data)
        self.assertFalse(Review.objects.get().photo)
        Review.objects.all().delete()
        self.client.post(self.url, {**self.data, "email": "b@test.com", "photo": make_image("p.jpg")}, REMOTE_ADDR="10.0.0.9")
        review = Review.objects.get()
        storage, name = review.photo.storage, review.photo.name
        self.assertTrue(storage.exists(name))
        review.delete()
        self.assertFalse(storage.exists(name))

    def test_admin_added_review_can_have_photo_and_is_labelled(self):
        self.client.force_login(User.objects.create_superuser("o@test.com", "o@test.com", "Owner-Pass-12345"))
        self.client.post(reverse("dashboard:review_add"), {
            "name": "Sarah A.", "product": self.product.pk, "rating": 5, "title": "From the shop", "body": "Genuine words",
            "review_date": "2026-11-01", "status": "approved", "photo": make_image("shop.jpg")})
        review = Review.objects.get()
        self.assertEqual(review.source, Review.Source.ADMIN)
        self.assertTrue(review.photo)
        self.assertContains(self.client.get(self.product.get_absolute_url()), "Added by our team")


class VariationDescriptionTests(VariationMixin, TestCase):
    def setUp(self):
        self.make_variable()
        self.v = self.add_variation("OH-ROSE-M", [self.rose, self.m], description="Rose gold band, size M")

    def test_description_reaches_the_product_page(self):
        r = self.client.get(self.product.get_absolute_url())
        self.assertContains(r, 'id="pdpVariationNote"')
        data = r.context["variation_data"]
        variations = data["variations"] if isinstance(data, dict) else data
        self.assertEqual(variations[0]["description"], "Rose gold band, size M")

    def test_description_editable_in_dashboard(self):
        self.client.force_login(User.objects.create_superuser("o@test.com", "o@test.com", "Owner-Pass-12345"))
        url = reverse("dashboard:variation_edit", args=[self.product.pk, self.v.pk])
        self.assertContains(self.client.get(url), 'name="description"')


class GalleryTests(MediaTestMixin, TestCase):
    def setUp(self):
        from apps.products.tests.helpers import make_catalogue

        self.cat, self.yellow, self.rose, self.product = make_catalogue()
        self.imgs = [ProductImage.objects.create(product=self.product, image=make_image(f"g{i}.jpg"), sort_order=i)
                     for i in range(3)]
        self.client.force_login(User.objects.create_superuser("o@test.com", "o@test.com", "Owner-Pass-12345"))
        self.url = reverse("dashboard:product_edit", args=[self.product.pk])

    def form_data(self, featured=(), order=(0, 1, 2)):
        r = self.client.get(self.url)
        form = r.context["form"]
        data = {}
        for name, field in form.fields.items():
            value = form.initial.get(name, field.initial)
            if value is None or name in ("main_image", "gallery_upload"):
                continue
            if hasattr(value, "all"):
                data[name] = [o.pk for o in value.all()]
            elif isinstance(value, (list, tuple)):
                data[name] = [getattr(o, "pk", o) for o in value]
            elif isinstance(value, bool):
                if value:
                    data[name] = "on"
            else:
                data[name] = getattr(value, "pk", value)
        data.update({"images-TOTAL_FORMS": 3, "images-INITIAL_FORMS": 3, "images-MIN_NUM_FORMS": 0,
                     "images-MAX_NUM_FORMS": 1000})
        for i, img in enumerate(self.imgs):
            data[f"images-{i}-id"] = img.pk
            data[f"images-{i}-alt_text"] = f"alt {i}"
            data[f"images-{i}-sort_order"] = order[i]
            if i in featured:
                data[f"images-{i}-is_featured"] = "on"
        return data

    def test_set_featured_image_used_everywhere(self):
        r = self.client.post(self.url, self.form_data(featured=(2,)))
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["formset"].errors)
        self.product.refresh_from_db()
        self.assertEqual(self.product.display_image.name, self.imgs[2].image.name)
        self.assertEqual(list(self.product.images.values_list("pk", flat=True))[0], self.imgs[2].pk)  # shown first
        page = self.client.get(self.product.get_absolute_url())
        self.assertEqual(page.context["initial_gallery"][0]["src"], self.imgs[2].image.url)

    def test_only_one_featured_image(self):
        r = self.client.post(self.url, self.form_data(featured=(0, 1)))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Choose only one featured image.")
        ProductImage.objects.filter(pk=self.imgs[0].pk).update(is_featured=True)
        self.imgs[1].is_featured = True
        self.imgs[1].save()
        self.assertEqual(ProductImage.objects.filter(is_featured=True).count(), 1)

    def test_reorder_gallery(self):
        self.client.post(self.url, self.form_data(order=(30, 10, 20)))
        ordered = list(self.product.images.values_list("pk", flat=True))
        self.assertEqual(ordered, [self.imgs[1].pk, self.imgs[2].pk, self.imgs[0].pk])

    def test_gallery_controls_rendered(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'id="galleryGrid"')
        self.assertContains(r, "data-gallery-item>", count=3)
        self.assertContains(r, 'name="images-0-is_featured"')


class CustomCSSV3Tests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser("o@test.com", "o@test.com", "Owner-Pass-12345"))

    def publish(self, scope, css):
        url = reverse("dashboard:css_edit", args=[scope])
        self.client.post(url, {"draft_css": css, "is_active": "on", "action": "publish"})
        return url

    def test_reset_clears_css_and_keeps_a_revision(self):
        url = self.publish("home", ".hero-content h1 { color: #123456; }")
        self.client.post(url, {"action": "reset"})
        style = CustomStyle.objects.get(scope="home")
        self.assertEqual((style.css, style.draft_css), ("", ""))
        self.assertTrue(CustomStyleRevision.objects.filter(style=style, css__contains="#123456").exists())
        self.client.logout()
        self.assertNotContains(self.client.get("/"), "#123456")

    def test_cart_checkout_wishlist_css_are_separate(self):
        self.publish("cart", ".cart-only { color: #111111; }")
        self.publish("checkout", ".checkout-only { color: #222222; }")
        self.assertContains(self.client.get(reverse("cart:detail")), "#111111")
        self.assertNotContains(self.client.get(reverse("cart:detail")), "#222222")
        self.publish("wishlist", ".wish-only { color: #333333; }")
        self.assertContains(self.client.get(reverse("wishlist:list")), "#333333")
        self.assertNotContains(self.client.get(reverse("cart:detail")), "#333333")

    def test_migration_copies_old_bag_css_to_checkout(self):
        from django.apps import apps as global_apps

        migration = importlib.import_module("apps.website.migrations.0006_copy_cart_css_to_checkout")
        CustomStyle.objects.create(scope="cart", css=".old { color: red; }", draft_css=".old { color: red; }")
        migration.copy_cart_css(global_apps, None)
        self.assertEqual(CustomStyle.objects.get(scope="checkout").css, ".old { color: red; }")
        migration.copy_cart_css(global_apps, None)  # never duplicates or overwrites
        self.assertEqual(CustomStyle.objects.filter(scope="checkout").count(), 1)


class EditablePageTextTests(TestCase):
    def test_sign_in_register_and_wishlist_texts_editable(self):
        owner = User.objects.create_superuser("o@test.com", "o@test.com", "Owner-Pass-12345")
        self.client.force_login(owner)
        for key, heading in [("login", "Welcome to H Diamond"), ("register", "Join H Diamond"),
                             ("wishlist", "Pieces you love")]:
            self.assertContains(self.client.get(reverse("dashboard:system_pages")), key)
            r = self.client.post(reverse("dashboard:system_page_edit", args=[key]),
                                 {"heading": heading, "intro": f"{key} intro text", "eyebrow": ""})
            self.assertEqual(r.status_code, 302)
            self.assertEqual(SystemPage.get(key).heading, heading)
        self.assertContains(self.client.get(reverse("wishlist:list")), "Pieces you love")
        self.client.logout()
        self.assertContains(self.client.get(reverse("customers:login")), "Welcome to H Diamond")
        self.assertContains(self.client.get(reverse("customers:login")), "login intro text")
        self.assertContains(self.client.get(reverse("customers:register")), "Join H Diamond")

    def test_defaults_keep_original_wording(self):
        self.assertContains(self.client.get(reverse("customers:login")), "<h1>Sign in</h1>", html=False)
        self.assertContains(self.client.get(reverse("customers:register")), "Create an account")


class DashboardUITests(TestCase):
    def test_confirmation_dialog_and_loading_state_present(self):
        self.client.force_login(User.objects.create_superuser("o@test.com", "o@test.com", "Owner-Pass-12345"))
        html = self.client.get(reverse("dashboard:home")).content.decode()
        self.assertIn('id="confirmModal"', html)
        self.assertIn("is-loading", html)
        self.assertNotIn("window.confirm(", html)

    def test_no_business_records_created_by_any_page_visit(self):
        for url in ["/", "/shop/", reverse("customers:login"), reverse("customers:register"), reverse("cart:detail")]:
            self.client.get(url)
        self.assertEqual((User.objects.count(), Order.objects.count(), Review.objects.count()), (0, 0, 0))
