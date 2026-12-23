from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.advertisements.views import CustomerBannerListView

from . import views

router = DefaultRouter()
router.register("products", views.ProductViewSet, basename="product")

urlpatterns = [
    path("categories/", views.CategoryListView.as_view(), name="category-list"),
    path("featured/", views.FeaturedProductsView.as_view(), name="featured-products"),
    path("banners/", CustomerBannerListView.as_view(), name="banners"),
    path("home/", views.HomeFeedView.as_view(), name="home-feed"),
    *router.urls,
]
