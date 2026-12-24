"""Dashboard › product › “Variation images & gallery”: the photos of every metal colour in one place.

It works on the same photos as the rest of the product page (ProductImage rows tagged with a metal colour), so there is
one gallery system. Every change is saved at once, one photo per request (hosts limit the size of a request).

A variation may also have photos of its own. When colour is the variation's only option they are the colour's photos
too: they are listed here in the order customers see, and join the colour's gallery at the first change (the files stay
where they are). When there are other options as well (e.g. shape), they stay with their variation and are only mentioned.
"""
from django import forms
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Max
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.views import View

from apps.products.media import _photo_name, colour_key, colour_photos, colour_slug, product_colours, product_media
from apps.products.models import MetalColour, Product, ProductImage, VariationImage, validate_image_size

from .views import StaffRequiredMixin

FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "AVIF"}
MAX_PHOTOS = 40  # per colour
SHARED = "all-colours"  # photos that belong to no colour


class PhotoForm(forms.Form):
    photo = forms.ImageField(validators=[validate_image_size])

    def clean_photo(self):
        photo = self.cleaned_data["photo"]
        if photo.image.format not in FORMATS:
            raise forms.ValidationError("Please use a JPG, PNG, WebP, GIF or AVIF picture.")
        return photo


def load_product(pk):
    return get_object_or_404(Product.objects.select_related("default_colour").prefetch_related(
        "metal_colours", "images__metal_colour", "variations__gallery_images",
        "variations__attribute_values__attribute"), pk=pk)


def _colours_of(product):
    """[(name, hex, swatch picture)] of every colour the product comes in, in its own order."""
    found = {}
    if product.is_variable:
        values = [v for var in product.variations.all() for v in var.attribute_values.all()]
        values += list(product.variation_values.select_related("attribute"))
        for v in sorted(values, key=lambda v: (v.sort_order, v.pk)):
            if v.attribute.display == "swatches":
                found.setdefault(colour_key(v.value), (v.value, v.colour, v.image))
    else:
        for c in product_colours(product):
            found.setdefault(colour_key(c.name), (c.name, c.hex_code, c.swatch_image))
    # A colour that has photos but isn't offered any more is still listed, so no photo is out of reach.
    for image in product.images.all():
        if image.metal_colour_id:
            c = image.metal_colour
            found.setdefault(colour_key(c.name), (c.name, c.hex_code, c.swatch_image))
    return list(found.values())


def colour_groups(product):
    """One entry per metal colour, then the photos shared by every colour."""
    media = product_media(product)
    images = list(product.images.all())
    variations = list(product.variations.all()) if product.is_variable else []
    groups = []
    for name, hex_code, swatch in _colours_of(product):
        key = colour_key(name)
        rows = [i for i in images if i.metal_colour_id and colour_key(i.metal_colour.name) == key]
        own, elsewhere = [], []
        for var in variations:
            values = list(var.attribute_values.all())
            if key not in (colour_key(v.value) for v in values) or not var.gallery:
                continue
            if len(values) > 1:
                elsewhere.append(var)
                continue
            own += [("v", var.pk, var.image)] if var.image else []
            own += [("g", g.pk, g.image) for g in var.gallery_images.all()]
        photos = [{"id": f"{kind}{pk}", "src": file.url, "name": file.name} for kind, pk, file in own]
        photos += [{"id": f"p{i.pk}", "src": i.image.url, "name": i.image.name, "row": i} for i in rows]
        if own:  # the order customers see; the same picture uploaded twice is listed once
            shown = [_photo_name(p) for p in colour_photos(name, media, variations)]
            seen, unique = set(), []
            for p in sorted(photos, key=lambda p: "row" not in p):  # the gallery's copy wins
                if _photo_name(p) not in seen:
                    seen.add(_photo_name(p))
                    unique.append(p)
            photos = sorted(unique, key=lambda p: shown.index(_photo_name(p)) if _photo_name(p) in shown else len(shown))
        groups.append({"slug": colour_slug(name), "name": name, "hex": hex_code or "#ddd", "swatch": swatch,
                       "photos": photos, "own": own, "elsewhere": elsewhere, "shared": False})
    groups.append({"slug": SHARED, "name": "All colours (shared photos)", "photos": [
        {"id": f"p{i.pk}", "src": i.image.url, "name": i.image.name, "row": i} for i in images if not i.metal_colour_id],
        "own": [], "elsewhere": [], "shared": True})
    return groups


def _metal_colour(group):
    """The MetalColour the photos are tagged with; a colour that exists only as an attribute value gets one."""
    if group["shared"]:
        return None
    colour = next((c for c in MetalColour.objects.all() if colour_key(c.name) == colour_key(group["name"])), None)
    if colour is None:
        hex_code = group["hex"] if len(group["hex"]) == 7 else ""
        colour = MetalColour.objects.create(name=group["name"][:60], hex_code=hex_code,
                                            sort_order=(MetalColour.objects.aggregate(m=Max("sort_order"))["m"] or 0) + 1)
    return colour


def _join_gallery(product, group):
    """Make every photo of the colour a gallery photo of the product, in the order shown now. No file is moved."""
    if not group["own"]:
        return
    colour = _metal_colour(group)
    for n, photo in enumerate(group["photos"]):
        if "row" in photo:
            ProductImage.objects.filter(pk=photo["row"].pk).update(sort_order=n)
            continue
        row = ProductImage(product=product, metal_colour=colour, sort_order=n)
        row.image.name = photo["name"]
        row.save()
        photo.update(row=row, id=f"p{row.pk}", was=photo["id"])
    ids = {kind: [pk for k, pk, _ in group["own"] if k == kind] for kind in "vg"}
    product.variations.filter(pk__in=ids["v"]).update(image="")
    VariationImage.objects.filter(pk__in=ids["g"], variation__product=product).delete()  # the rows only


def _put_in_order(rows):
    """First = the colour's main photo. If one of them is the product's “Featured” photo, the first one becomes it:
    a featured photo is always shown first."""
    featured = any(r.is_featured for r in rows)
    for n, row in enumerate(rows):
        ProductImage.objects.filter(pk=row.pk).update(sort_order=n, is_featured=featured and n == 0)


def _remove_file(name):
    """Delete a file from storage unless something else still uses it (e.g. a copy of the product)."""
    in_use = (ProductImage.objects.filter(image=name).exists() or VariationImage.objects.filter(image=name).exists()
              or Product.objects.filter(main_image=name).exists()
              or Product.objects.filter(variations__image=name).exists())
    if name and not in_use:
        default_storage.delete(name)


class ColourGalleryView(StaffRequiredMixin, View):
    """POST colour=<slug> and action=upload|replace|main|delete|order. Answers with the colour's new gallery."""

    http_method_names = ["post"]

    def error(self, text, status=400):
        return JsonResponse({"error": text}, status=status)

    def post(self, request, pk):
        product = load_product(pk)
        group = next((g for g in colour_groups(product) if g["slug"] == request.POST.get("colour")), None)
        if group is None:
            return self.error("This colour is not part of the product any more. Reload the page.", 404)
        action = request.POST.get("action")
        photo_id = request.POST.get("photo_id", "")
        photo = next((p for p in group["photos"] if p["id"] == photo_id), None)
        upload = None
        if action in ("upload", "replace"):
            form = PhotoForm(request.POST, request.FILES)
            if not form.is_valid():
                return self.error(" ".join(form.errors.get("photo", ["Choose a photo."])))
            upload = form.cleaned_data["photo"]
        if action == "upload" and len(group["photos"]) >= MAX_PHOTOS:
            return self.error(f"A colour can have up to {MAX_PHOTOS} photos.")
        if action in ("replace", "main", "delete") and photo is None:
            return self.error("This photo is not there any more. Reload the page.", 404)
        order = [x for x in request.POST.get("order", "").split(",") if x]
        if action == "order" and sorted(order) != sorted(p["id"] for p in group["photos"]):
            return self.error("The photos have changed. Reload the page and try again.", 409)
        if action not in ("upload", "replace", "main", "delete", "order"):
            return self.error("Unknown action.")

        joined = [f"{kind}{pk}" for kind, pk, _ in group["own"]]
        with transaction.atomic():
            Product.objects.select_for_update().filter(pk=product.pk).first()  # one change at a time per product
            _join_gallery(product, group)
            rows = [ProductImage.objects.get(pk=p["row"].pk) for p in group["photos"]]
            current = next((r for r, p in zip(rows, group["photos"]) if p is photo), None)
            if action == "upload":
                row = ProductImage(product=product, metal_colour=_metal_colour(group), image=upload)
                row.save()
                rows.insert(0 if request.POST.get("main") else len(rows), row)
            elif action == "replace":
                old = current.image.name
                current.image = upload
                current.save()
                transaction.on_commit(lambda: _remove_file(old))
            elif action == "main":
                rows.remove(current)
                rows.insert(0, current)
            elif action == "delete":
                rows.remove(current)
                old = current.image.name
                if current.is_featured and rows:
                    ProductImage.objects.filter(pk=rows[0].pk).update(is_featured=True)
                    rows[0].is_featured = True
                ProductImage.objects.filter(pk=current.pk).delete()  # the file goes below, if nothing else uses it
                transaction.on_commit(lambda: _remove_file(old))
            elif action == "order":
                place = {p["id"]: n for n, p in enumerate(group["photos"])}
                place.update({p["was"]: n for n, p in enumerate(group["photos"]) if "was" in p})
                rows = [rows[place[x]] for x in order]
            _put_in_order(rows)
        product = load_product(pk)
        fresh = next((g for g in colour_groups(product) if g["slug"] == group["slug"]), None)
        return JsonResponse({
            # None: the last photo of a colour the product isn't offered in is gone, and so is its group
            "html": render_to_string("dashboard/products/_colour_gallery.html", {"g": fresh, "product": product},
                                     request) if fresh else "",
            # The same photos are in the sidebar's “Product gallery” form: it follows, so saving the form later
            # doesn't undo this change.
            "images": [{"id": i.pk, "sort": i.sort_order, "featured": i.is_featured, "src": i.image.url}
                       for i in product.images.all()],
            "joined": joined,
        })
