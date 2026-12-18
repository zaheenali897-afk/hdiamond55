from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.products.models import Product

from .models import WishlistItem


@login_required
def wishlist(request):
    items = request.user.wishlist.select_related("product").filter(product__is_active=True)
    return render(request, "wishlist/wishlist.html", {"items": items})


@login_required
@require_POST
def toggle(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    item, created = WishlistItem.objects.get_or_create(user=request.user, product=product)
    if created:
        messages.success(request, f"{product.name} saved to your wishlist.")
    else:
        item.delete()
        messages.success(request, f"{product.name} removed from your wishlist.")
    nxt = request.POST.get("next")
    if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}):
        return redirect(nxt)
    return redirect(product.get_absolute_url())
