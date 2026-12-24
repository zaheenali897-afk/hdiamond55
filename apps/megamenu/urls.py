from django.urls import path

from .views import CollectionView

app_name = "megamenu"

urlpatterns = [path("<slug:slug>/", CollectionView.as_view(), name="collection")]
