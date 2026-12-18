from django.contrib import admin

from .models import FAQ, ContentCard, HomePage, NavLink, Page, PaymentIcon, SiteSettings

admin.site.register([SiteSettings, HomePage, Page])
admin.site.register(ContentCard, list_display=("title", "section", "sort_order", "is_active"), list_filter=("section",))
admin.site.register(NavLink, list_display=("label", "location", "url", "sort_order", "is_active"), list_filter=("location",))
admin.site.register(FAQ, list_display=("question", "group", "sort_order", "is_active"), list_filter=("group",))
admin.site.register(PaymentIcon, list_display=("name", "sort_order", "is_active"))
