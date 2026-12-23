from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from rest_framework.routers import SimpleRouter

from apps.addresses.views import AddressViewSet
from apps.advertisements.views import BannerClickView
from apps.common.views import PublicConfigView, health_live, health_ready
from apps.customers.views import CustomerProfileView
from apps.notifications.views import DeviceDetailView, DeviceRegisterView, NotificationViewSet
from apps.telegram_accounts.views import MiniAppLoginView

router = SimpleRouter()
router.register("addresses", AddressViewSet, basename="address")
router.register("notifications", NotificationViewSet, basename="notification")

api_v1 = [
    path("config/", PublicConfigView.as_view(), name="public-config"),
    path("auth/telegram/", MiniAppLoginView.as_view(), name="telegram-login"),
    path("auth/", include("apps.authentication.urls")),
    path("bot/", include("apps.telegram_accounts.urls")),
    path("customers/me/", CustomerProfileView.as_view(), name="customer-profile"),
    path("catalog/", include("apps.catalog.urls")),
    path("catalog/banners/<uuid:banner_id>/click/", BannerClickView.as_view(), name="banner-click"),
    path("cart/", include("apps.cart.urls")),
    path("orders/", include("apps.orders.urls")),
    path("payments/", include("apps.payments.urls")),
    path("courier/", include("apps.couriers.urls")),
    path("devices/register/", DeviceRegisterView.as_view(), name="device-register"),
    path("devices/<uuid:device_id>/", DeviceDetailView.as_view(), name="device-detail"),
    path("support/", include("apps.support.urls")),
    path("admin/", include("apps.adminpanel.urls")),
    *router.urls,
]

urlpatterns = [
    path("health/live/", health_live),
    path("health/ready/", health_ready),
    path("api/v1/", include(api_v1)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    path("django-admin/", admin.site.urls),
]

if settings.DEBUG:
    from django.conf.urls.static import static

    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
