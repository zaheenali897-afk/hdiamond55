"""Django's built-in admin (/django-admin/) — kept for superuser maintenance.
Day-to-day management happens in the custom dashboard (/dashboard/)."""
from django.contrib import admin

from .models import (
    Attribute, AttributeValue, Category, DiamondShape, MetalColour, Product, ProductImage, ProductVariation, Review, RingSize,
)


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "sku", "category", "regular_price", "sale_price", "stock_quantity", "is_active", "is_featured")
    list_filter = ("is_active", "is_featured", "is_new_arrival", "is_best_seller", "category", "metal_type")
    search_fields = ("name", "sku", "short_description")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("metal_colours", "ring_sizes", "variation_attributes")
    inlines = [ProductImageInline]


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "parent", "sort_order", "is_active", "show_in_menu")
    prepopulated_fields = {"slug": ("name",)}


for model in (MetalColour, DiamondShape, RingSize):
    admin.site.register(model, list_display=("name", "sort_order", "is_active"), prepopulated_fields={"slug": ("name",)})

admin.site.register(Review, list_display=("product", "display_name", "rating", "status", "source", "review_date"),
                    list_filter=("status", "source", "rating"))


class AttributeValueInline(admin.TabularInline):
    model = AttributeValue
    extra = 0


@admin.register(Attribute)
class AttributeAdmin(admin.ModelAdmin):
    list_display = ("name", "display", "sort_order", "is_active")
    inlines = [AttributeValueInline]


@admin.register(ProductVariation)
class ProductVariationAdmin(admin.ModelAdmin):
    list_display = ("sku", "product", "regular_price", "sale_price", "stock_quantity", "availability", "is_active")
    list_filter = ("is_active", "availability")
    search_fields = ("sku", "product__name")
    filter_horizontal = ("attribute_values",)
