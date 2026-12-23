from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from apps.common.geo import point_to_dict
from apps.common.models import SystemSettings
from apps.couriers.models import CourierProfile
from apps.couriers.selectors import courier_public_location
from apps.orders.models import ACTIVE_COURIER_STATUSES, Order, OrderStatus


def live_map_snapshot() -> dict:
    s = SystemSettings.load()
    fresh = timezone.now() - timedelta(seconds=s.courier_location_stale_seconds)
    busy = {}
    for o in Order.objects.filter(status__in=ACTIVE_COURIER_STATUSES).values("courier_id"):
        busy[o["courier_id"]] = busy.get(o["courier_id"], 0) + 1
    couriers = []
    for p in CourierProfile.objects.filter(is_online=True, is_authorized=True).select_related("user"):
        loc = courier_public_location(p.user_id)
        couriers.append({
            "courier_id": str(p.user_id), "full_name": p.user.full_name, "phone": p.user.phone, "is_online": True,
            "active_orders": busy.get(p.user_id, 0), "availability": "BUSY" if busy.get(p.user_id) else "AVAILABLE",
            "location": loc, "location_stale": not p.last_location_at or p.last_location_at < fresh,
        })
    orders = []
    for o in Order.objects.filter(status__in=[OrderStatus.READY_FOR_DISPATCH, *ACTIVE_COURIER_STATUSES]).select_related("courier")[:500]:
        orders.append({
            "order_id": str(o.id), "order_number": o.order_number, "status": o.status,
            "destination": point_to_dict(o.delivery_location), "courier_id": str(o.courier_id) if o.courier_id else None,
            "courier_name": o.courier.full_name if o.courier_id else None, "total_amount": str(o.total_amount),
            "is_flagged": o.is_flagged,
        })
    return {"couriers": couriers, "orders": orders, "generated_at": timezone.now().isoformat()}
