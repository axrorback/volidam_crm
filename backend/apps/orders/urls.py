from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("", views.CustomerOrderViewSet, basename="customer-order")

urlpatterns = [
    path("<uuid:pk>/tracking/", views.OrderTrackingViewSet.as_view({"get": "retrieve"}), name="order-tracking"),
    *router.urls,
]
