from django.urls import path

from . import views

app_name = "orders"

urlpatterns = [
    path("checkout/", views.checkout, name="checkout"),
    path("order/<str:number>/thank-you/", views.confirmation, name="confirmation"),
    path("order/<str:number>/invoice.pdf", views.invoice, name="invoice"),
]
