from django.urls import path

from . import views

app_name = "products"

urlpatterns = [
    path("shop/", views.ShopView.as_view(), name="shop"),
    path("shop/category/<slug:slug>/", views.ShopView.as_view(), name="category"),
    path("product/<slug:slug>/", views.ProductDetailView.as_view(), name="detail"),
    path("product/<slug:slug>/review/", views.add_review, name="add_review"),
]
