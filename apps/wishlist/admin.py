from django.contrib import admin

from .models import WishlistItem

admin.site.register(WishlistItem, list_display=("user", "product", "created_at"))
