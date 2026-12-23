from __future__ import annotations

from django.core.cache import cache
from django.db.models import Count, Q

from apps.common.models import SystemSettings


def location_cache_key(courier_user_id) -> str:
    return f"courier:loc:{courier_user_id}"


def courier_public_location(courier_user_id) -> dict | None:
    """Latest location (from Redis, falling back to DB)."""
    loc = cache.get(location_cache_key(courier_user_id))
    if loc:
        return loc
    from .models import CourierProfile

    p = CourierProfile.objects.filter(user_id=courier_user_id).only("last_location", "last_location_at", "last_location_accuracy").first()
    if not p or not p.last_location:
        return None
    return {
        "latitude": p.last_location.y, "longitude": p.last_location.x,
        "accuracy": p.last_location_accuracy, "recorded_at": p.last_location_at.isoformat() if p.last_location_at else None,
    }


def active_order_count(courier_user_id) -> int:
    from apps.orders.models import ACTIVE_COURIER_STATUSES, Order

    return Order.objects.filter(courier_id=courier_user_id, status__in=ACTIVE_COURIER_STATUSES).count()


def capacity_for(profile) -> tuple[int, int]:
    s = SystemSettings.load()
    return (
        profile.vehicle_capacity_liters or s.courier_default_capacity_liters,
        profile.max_active_orders or s.courier_max_active_orders,
    )


def courier_statistics(profile, date_from=None, date_to=None) -> dict:
    from django.db.models import Sum

    from apps.orders.models import Order, OrderStatus
    from apps.payments.models import Payment

    qs = Order.objects.filter(courier=profile.user)
    if date_from:
        qs = qs.filter(created_at__gte=date_from)
    if date_to:
        qs = qs.filter(created_at__lt=date_to)
    agg = qs.aggregate(
        delivered=Count("id", filter=Q(status=OrderStatus.DELIVERED)),
        failed=Count("id", filter=Q(status__in=[OrderStatus.FAILED_DELIVERY, OrderStatus.RETURNED])),
        active=Count("id", filter=Q(status__in=[OrderStatus.ASSIGNED, OrderStatus.ACCEPTED, OrderStatus.PICKED_UP, OrderStatus.ON_THE_WAY])),
        revenue=Sum("total_amount", filter=Q(status=OrderStatus.DELIVERED)),
        fees=Sum("delivery_fee", filter=Q(status=OrderStatus.DELIVERED)),
    )
    cash = Payment.objects.filter(order__in=qs.filter(status=OrderStatus.DELIVERED), is_active=True).aggregate(v=Sum("collected_amount"))["v"]
    from apps.dispatch.models import DispatchOffer

    offers = DispatchOffer.objects.filter(courier=profile.user)
    if date_from:
        offers = offers.filter(created_at__gte=date_from)
    if date_to:
        offers = offers.filter(created_at__lt=date_to)
    offer_agg = offers.aggregate(
        accepted=Count("id", filter=Q(status="ACCEPTED")),
        rejected=Count("id", filter=Q(status="REJECTED")),
        expired=Count("id", filter=Q(status="EXPIRED")),
    )
    return {
        "delivered": agg["delivered"],
        "failed": agg["failed"],
        "active": agg["active"],
        "cash_collected": str(cash or 0),
        "delivered_value": str(agg["revenue"] or 0),
        "delivery_fees": str(agg["fees"] or 0),
        "offers_accepted": offer_agg["accepted"],
        "offers_rejected": offer_agg["rejected"],
        "offers_expired": offer_agg["expired"],
        "lifetime_delivered": profile.total_delivered,
        "lifetime_failed": profile.total_failed,
        "average_delivery_seconds": profile.average_delivery_seconds,
    }
