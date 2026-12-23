from django.urls import path

from . import consumers

websocket_urlpatterns = [
    path("ws/notifications/", consumers.NotificationConsumer.as_asgi()),
    path("ws/courier/", consumers.CourierConsumer.as_asgi()),
    path("ws/courier/location/", consumers.CourierConsumer.as_asgi()),
    path("ws/orders/<uuid:order_id>/tracking/", consumers.OrderTrackingConsumer.as_asgi()),
    path("ws/admin/live/", consumers.AdminLiveConsumer.as_asgi()),
    path("ws/support/operator/", consumers.SupportOperatorConsumer.as_asgi()),
    path("ws/support/<uuid:conversation_id>/", consumers.SupportConversationConsumer.as_asgi()),
]
