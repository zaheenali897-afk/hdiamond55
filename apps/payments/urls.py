from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("checkout/payment-options/", views.options, name="options"),
    path("order/<str:number>/pay/", views.pay, name="pay"),
    path("payments/return/<str:token>/", views.come_back, name="return"),
    path("payments/webhook/<slug:code>/", views.webhook, name="webhook"),
]
