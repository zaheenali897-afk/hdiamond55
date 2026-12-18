from django.contrib import admin

from .models import Address

admin.site.register(Address, list_display=("full_name", "user", "city", "postcode", "is_default"))
