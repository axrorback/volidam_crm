from apps.couriers.selectors import courier_public_location

from .models import TRACKABLE_COURIER_STATUSES, Order
from .serializers import OrderStatusHistorySerializer

TIMELINE_STEPS = ["PENDING_PAYMENT", "CONFIRMED", "PREPARING", "READY_FOR_DISPATCH", "ACCEPTED", "PICKED_UP", "ON_THE_WAY", "DELIVERED"]


def order_detail_qs():
    return Order.objects.select_related("courier", "customer", "rating").prefetch_related("items", "history", "payments")


def tracking_payload(order: Order) -> dict:
    """Customer-facing tracking state. Courier location is exposed only while
    the courier is actively handling this order."""
    courier = None
    if order.courier_id:
        courier = {"id": str(order.courier_id), "full_name": order.courier.full_name}
        if order.status in TRACKABLE_COURIER_STATUSES:
            courier["phone"] = order.courier.phone
            courier["location"] = courier_public_location(order.courier_id)
    reached = {h.new_status: h.created_at for h in order.history.all()}
    timeline = [{"status": s, "reached_at": reached.get(s)} for s in TIMELINE_STEPS]
    return {
        "order_id": str(order.id),
        "order_number": order.order_number,
        "status": order.status,
        "payment_status": order.payment_status,
        "destination": {"latitude": order.delivery_location.y, "longitude": order.delivery_location.x},
        "courier": courier,
        "timeline": timeline,
        "history": OrderStatusHistorySerializer(order.history.all(), many=True).data,
        "is_active": not order.is_final,
    }
