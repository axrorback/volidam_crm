from __future__ import annotations

from django.db import transaction
from django.db.models import Avg

from apps.common.exceptions import Conflict, NotFound
from apps.couriers.models import CourierProfile
from apps.orders.models import Order, OrderStatus

from .models import Rating


@transaction.atomic
def rate_order(order_id, customer, *, stars: int, comment: str | None = None) -> Rating:
    """Create or change the rating. ``comment=None`` keeps an existing comment."""
    order = Order.objects.select_for_update().filter(pk=order_id, customer=customer).first()
    if order is None:
        raise NotFound("Order not found.")
    if order.status != OrderStatus.DELIVERED:
        raise Conflict("Only delivered orders can be rated.", "ORDER_NOT_DELIVERED")
    values = {"stars": stars, "customer": customer, "courier_id": order.courier_id}
    if comment is not None:
        values["comment"] = comment.strip()[:500]
    rating, _ = Rating.objects.update_or_create(order=order, defaults=values)
    average = Rating.objects.filter(courier_id=order.courier_id).aggregate(v=Avg("stars"))["v"]
    CourierProfile.objects.filter(user_id=order.courier_id).update(rating=round(average, 2))
    return rating
