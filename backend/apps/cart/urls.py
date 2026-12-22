from django.urls import path

from . import views

urlpatterns = [
    path("", views.CartView.as_view(), name="cart"),
    path("items/", views.CartItemsView.as_view(), name="cart-items"),
    path("items/<uuid:item_id>/", views.CartItemDetailView.as_view(), name="cart-item"),
    path("products/<uuid:product_id>/", views.CartProductView.as_view(), name="cart-product"),
    path("clear/", views.CartClearView.as_view(), name="cart-clear"),
]
