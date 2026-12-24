from django.http import Http404
from django.shortcuts import redirect

from apps.products.views import ShopView

from .models import MegaMenuItem


class CollectionView(ShopView):
    """/collection/<slug>/ — the shop with a menu item's filters already applied, under its own title and address.

    It is the normal shop page (same products, cards, filters and sorting). Changing or removing a filter continues
    on the shop / category page."""

    def dispatch(self, request, *args, **kwargs):
        self.item = (MegaMenuItem.objects.select_related("column__menu", *MegaMenuItem.RELATED)
                     .filter(slug=kwargs["slug"]).first())
        if self.item is None:
            raise Http404("No such collection")
        if not self.item.is_active or not self.item.has_own_page:  # hidden, or it opens another page
            return redirect(self.item.shop_url() if self.item.destination == "products" else self.item.url)
        return super().dispatch(request, *args, **kwargs)

    def get_category(self):
        category = self.item.category
        if category is not None and not category.is_active:
            raise Http404("This category is hidden")
        return category

    def get_filters(self):
        filters = self.request.GET.copy()
        for param, value in self.item.filters().items():
            filters[param] = value
        return filters

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(collection=self.item, active_nav_id=self.item.column.menu.nav_link_id)
        return ctx
