from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("customers", views.CustomerAdminViewSet, basename="admin-customer")
router.register("couriers", views.CourierAdminViewSet, basename="admin-courier")
router.register("staff", views.OperatorAdminViewSet, basename="admin-staff")
router.register("categories", views.CategoryAdminViewSet, basename="admin-category")
router.register("products", views.ProductAdminViewSet, basename="admin-product")
router.register("warehouses", views.WarehouseAdminViewSet, basename="admin-warehouse")
router.register("stocks", views.StockAdminViewSet, basename="admin-stock")
router.register("orders", views.OrderAdminViewSet, basename="admin-order")
router.register("payments", views.PaymentAdminViewSet, basename="admin-payment")
router.register("delivery-proofs", views.DeliveryProofAdminViewSet, basename="admin-delivery-proof")
router.register("ratings", views.RatingAdminViewSet, basename="admin-rating")
router.register("advertisements", views.AdvertisementAdminViewSet, basename="admin-advertisement")
router.register("broadcasts", views.BroadcastAdminViewSet, basename="admin-broadcast")
router.register("audit-logs", views.AuditLogViewSet, basename="admin-audit")

urlpatterns = [
    path("settings/", views.SettingsView.as_view(), name="admin-settings"),
    path("live/", views.LiveMapView.as_view(), name="admin-live"),
    path("analytics/<str:report>/", views.AnalyticsView.as_view(), name="admin-analytics"),
    *router.urls,
]
