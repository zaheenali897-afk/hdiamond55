from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views, views_catalogue as cat, views_content as content, views_gallery as gallery, views_megamenu as mega
from .views_owner import OwnerEmailView

app_name = "dashboard"

urlpatterns = [
    path("login/", views.DashboardLoginView.as_view(), name="login"),
    path("logout/", views.DashboardLogoutView.as_view(), name="logout"),
    path("", views.DashboardHomeView.as_view(), name="home"),
    # Password (signed-in) and "forgot password" (by email)
    path("password/", content.PasswordChangeView.as_view(), name="password"),
    path("settings/owner-email/", OwnerEmailView.as_view(), name="owner_email"),
    path("password-reset/", auth_views.PasswordResetView.as_view(
        template_name="dashboard/password_reset/form.html",
        email_template_name="dashboard/password_reset/email.txt",
        subject_template_name="dashboard/password_reset/subject.txt",
        success_url=reverse_lazy("dashboard:password_reset_done")), name="password_reset"),
    path("password-reset/sent/", auth_views.PasswordResetDoneView.as_view(
        template_name="dashboard/password_reset/done.html"), name="password_reset_done"),
    path("password-reset/<uidb64>/<token>/", auth_views.PasswordResetConfirmView.as_view(
        template_name="dashboard/password_reset/confirm.html",
        success_url=reverse_lazy("dashboard:password_reset_complete")), name="password_reset_confirm"),
    path("password-reset/complete/", auth_views.PasswordResetCompleteView.as_view(
        template_name="dashboard/password_reset/complete.html"), name="password_reset_complete"),
    # Products & variations
    path("products/", views.ProductListView.as_view(), name="product_list"),
    path("products/add/", views.ProductFormView.as_view(), name="product_add"),
    path("products/bulk/", views.ProductBulkView.as_view(), name="product_bulk"),
    path("products/<int:pk>/edit/", views.ProductFormView.as_view(), name="product_edit"),
    path("products/<int:pk>/colour-gallery/", gallery.ColourGalleryView.as_view(), name="product_colour_gallery"),
    path("products/<int:pk>/delete/", views.ProductDeleteView.as_view(), name="product_delete"),
    path("products/<int:pk>/duplicate/", views.ProductDuplicateView.as_view(), name="product_duplicate"),
    path("products/<int:pk>/toggle/<str:field>/", views.ProductToggleView.as_view(), name="product_toggle"),
    path("products/<int:product_pk>/variations/add/", cat.VariationFormView.as_view(), name="variation_add"),
    path("products/<int:product_pk>/variations/stock/", cat.VariationStockView.as_view(), name="variation_stock"),
    path("products/<int:product_pk>/variations/<int:pk>/edit/", cat.VariationFormView.as_view(), name="variation_edit"),
    path("products/<int:product_pk>/variations/<int:pk>/delete/", cat.VariationDeleteView.as_view(), name="variation_delete"),
    path("products/<int:product_pk>/variations/<int:pk>/toggle/", cat.VariationToggleView.as_view(), name="variation_toggle"),
    path("variations/", cat.VariationListView.as_view(), name="variation_list"),
    path("attributes/", cat.AttributeListView.as_view(), name="attribute_list"),
    path("diamond-shapes/", cat.DiamondShapesView.as_view(), name="diamond_shapes"),
    path("attributes/add/", cat.AttributeFormView.as_view(), name="attribute_add"),
    path("attributes/<int:pk>/edit/", cat.AttributeFormView.as_view(), name="attribute_edit"),
    path("attributes/<int:pk>/delete/", cat.AttributeDeleteView.as_view(), name="attribute_delete"),
    # Reviews
    path("reviews/", cat.ReviewListView.as_view(), name="review_list"),
    path("reviews/add/", cat.ReviewFormView.as_view(), name="review_add"),
    path("reviews/<int:pk>/edit/", cat.ReviewFormView.as_view(), name="review_edit"),
    path("reviews/<int:pk>/delete/", cat.ReviewDeleteView.as_view(), name="review_delete"),
    path("reviews/<int:pk>/status/<str:status>/", cat.ReviewStatusView.as_view(), name="review_status"),
    # Orders
    path("orders/", views.OrderListView.as_view(), name="order_list"),
    path("orders/<int:pk>/", views.OrderDetailView.as_view(), name="order_detail"),
    path("orders/<int:pk>/invoice/", views.OrderInvoiceView.as_view(), name="order_invoice"),
    # Customers
    path("customers/", views.CustomerListView.as_view(), name="customer_list"),
    path("customers/<int:pk>/", views.CustomerDetailView.as_view(), name="customer_detail"),
    path("customers/<int:pk>/edit/", views.CustomerEditView.as_view(), name="customer_edit"),
    # Website
    path("website/settings/", views.SiteSettingsView.as_view(), name="site_settings"),
    path("website/footer/", views.FooterSettingsView.as_view(), name="footer_settings"),
    path("website/appearance/", views.AppearanceSettingsView.as_view(), name="appearance"),
    path("website/product-page/", views.ProductPageSettingsView.as_view(), name="product_page_settings"),
    path("website/homepage/", views.HomePageEditView.as_view(), name="homepage"),
    path("website/sections/", content.HomeSectionListView.as_view(), name="home_sections"),
    path("website/sections/add/", content.HomeSectionFormView.as_view(), name="home_section_add"),
    path("website/sections/order/", content.HomeSectionOrderView.as_view(), name="home_section_order"),
    path("website/sections/products/", content.HomeProductPickerView.as_view(), name="home_section_products"),
    path("website/sections/preview/", content.HomeSectionPreviewView.as_view(http_method_names=["post"]),
         name="home_section_preview_new"),
    path("website/sections/<int:pk>/preview/", content.HomeSectionPreviewView.as_view(), name="home_section_preview"),
    path("website/sections/<int:pk>/edit/", content.HomeSectionFormView.as_view(), name="home_section_edit"),
    path("website/sections/<int:pk>/delete/", content.HomeSectionDeleteView.as_view(), name="home_section_delete"),
    path("website/sections/<int:pk>/toggle/", content.HomeSectionToggleView.as_view(), name="home_section_toggle"),
    path("website/sections/<int:pk>/move/<str:direction>/", content.HomeSectionMoveView.as_view(), name="home_section_move"),
    path("website/page-texts/", content.SystemPageListView.as_view(), name="system_pages"),
    path("website/page-texts/<str:key>/", content.SystemPageEditView.as_view(), name="system_page_edit"),
    path("website/pages/", content.PageListView.as_view(), name="page_list"),
    path("website/pages/add/", content.PageFormView.as_view(), name="page_add"),
    path("website/pages/<int:pk>/edit/", content.PageFormView.as_view(), name="page_edit"),
    path("website/pages/<int:pk>/delete/", content.PageDeleteView.as_view(), name="page_delete"),
    path("website/pages/<int:pk>/toggle/", content.PageToggleView.as_view(), name="page_toggle"),
    # Mega menu
    path("website/mega-menu/", mega.MegaMenuListView.as_view(), name="mega_menus"),
    path("website/mega-menu/add/", mega.MegaMenuFormView.as_view(), name="mega_menu_add"),
    path("website/mega-menu/<int:pk>/", mega.MegaMenuFormView.as_view(), name="mega_menu_edit"),
    path("website/mega-menu/<int:menu_pk>/columns/add/", mega.MegaMenuColumnFormView.as_view(), name="mega_column_add"),
    path("website/mega-menu/<int:menu_pk>/columns/<int:pk>/", mega.MegaMenuColumnFormView.as_view(), name="mega_column_edit"),
    path("website/mega-menu/column/<int:column_pk>/items/add/", mega.MegaMenuItemFormView.as_view(), name="mega_item_add"),
    path("website/mega-menu/column/<int:column_pk>/items/<int:pk>/", mega.MegaMenuItemFormView.as_view(), name="mega_item_edit"),
    path("website/mega-menu/<str:kind>/<int:pk>/toggle/", mega.MegaToggleView.as_view(), name="mega_toggle"),
    path("website/mega-menu/<str:kind>/<int:pk>/move/<str:direction>/", mega.MegaMoveView.as_view(), name="mega_move"),
    path("website/mega-menu/<str:kind>/<int:pk>/delete/", mega.MegaDeleteView.as_view(), name="mega_delete"),
    path("website/mega-menu/<str:kind>/order/", mega.MegaOrderView.as_view(), name="mega_order"),
    path("website/css/", content.CustomStyleListView.as_view(), name="css_list"),
    path("website/css/page/<int:page_pk>/", content.CustomStyleEditView.as_view(), {"scope": "page"}, name="css_page_edit"),
    path("website/css/<str:scope>/", content.CustomStyleEditView.as_view(), name="css_edit"),
    path("messages/", content.ContactMessageListView.as_view(), name="message_list"),
    path("messages/<int:pk>/", content.ContactMessageDetailView.as_view(), name="message_detail"),
    path("appearance/dashboard-theme/", content.DashboardThemeView.as_view(), name="theme"),
    # Everything else (categories, colours, coupons, FAQs, blog, appointments …) — see resources.py
    path("manage/<slug:resource>/", views.ResourceListView.as_view(), name="resource_list"),
    path("manage/<slug:resource>/add/", views.ResourceFormView.as_view(), name="resource_add"),
    path("manage/<slug:resource>/<int:pk>/edit/", views.ResourceFormView.as_view(), name="resource_edit"),
    path("manage/<slug:resource>/<int:pk>/delete/", views.ResourceDeleteView.as_view(), name="resource_delete"),
    path("manage/<slug:resource>/<int:pk>/toggle/<str:field>/", views.ResourceToggleView.as_view(), name="resource_toggle"),
]
