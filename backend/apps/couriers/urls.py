from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("offers", views.CourierOfferViewSet, basename="courier-offer")
router.register("orders", views.CourierOrderViewSet, basename="courier-order")

urlpatterns = [
    path("profile/", views.CourierProfileView.as_view(), name="courier-profile"),
    path("online/", views.CourierOnlineView.as_view(), name="courier-online"),
    path("offline/", views.CourierOfflineView.as_view(), name="courier-offline"),
    path("shift/", views.CourierShiftView.as_view(), name="courier-shift"),
    path("statistics/", views.CourierStatisticsView.as_view(), name="courier-statistics"),
    path("location/", views.CourierLocationView.as_view(), name="courier-location"),
    path("banners/", views.CourierBannerView.as_view(), name="courier-banners"),
    *router.urls,
]
