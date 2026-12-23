from __future__ import annotations

import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.common import realtime
from apps.common.exceptions import Conflict, NotFound, ServiceError
from apps.common.models import SystemSettings
from apps.couriers.models import CourierProfile
from apps.events.outbox import emit_event
from apps.orders.models import Order, OrderStatus
from apps.orders.services import schedule_dispatch, transition

from .models import DispatchOffer, DispatchOfferOrder

logger = logging.getLogger(__name__)
S = OrderStatus


def offer_payload(offer: DispatchOffer) -> dict:
    links = list(offer.offer_orders.select_related("order").order_by("sequence"))
    orders = []
    for link in links:
        o = link.order
        addr = o.delivery_address
        orders.append({
            "order_id": str(o.id), "order_number": o.order_number, "sequence": link.sequence,
            "address": addr.get("full_address"), "latitude": o.delivery_location.y, "longitude": o.delivery_location.x,
            "total_amount": str(o.total_amount), "payment_method": o.payment_method, "payment_status": o.payment_status,
            "volume_liters": str(o.total_volume_liters), "item_count": sum(i.quantity for i in o.items.all()),
        })
    return {
        "offer_id": str(offer.id), "kind": offer.kind, "is_batch": offer.is_batch, "order_count": len(orders),
        "title": f"{len(orders)} ta yaqin buyurtma" if offer.is_batch else "Yangi buyurtma",
        "orders": orders, "distance_m": offer.distance_m, "route_km": offer.route_km,
        "estimated_minutes": offer.estimated_minutes, "expires_at": offer.expires_at.isoformat(), "status": offer.status,
    }


def publish_offer(offer_id) -> None:
    from apps.notifications.services import push_only

    offer = DispatchOffer.objects.filter(pk=offer_id, status=DispatchOffer.Status.PENDING).first()
    if offer is None:
        return
    payload = offer_payload(offer)
    event = "offer.batch" if offer.is_batch else "offer.new"
    realtime.send_now(realtime.courier_group(offer.courier_id), event, payload)
    body = f"{payload['order_count']} ta yaqin buyurtma mavjud" if offer.is_batch else f"{payload['orders'][0]['address']}"
    _enqueue_offer_task("send_courier_offer", offer.id)
    push_only(offer.courier_id, payload["title"], body, data={"type": event, "offer_id": str(offer.id)})


def _enqueue_offer_task(name: str, offer_id) -> None:
    """Mirror an offer in the courier bot. Dispatch keeps working if the broker is down."""
    from apps.telegram_accounts import tasks

    try:
        getattr(tasks, name).delay(str(offer_id))
    except Exception:
        logger.warning("Telegram offer task enqueue failed", extra={"offer_id": str(offer_id)}, exc_info=True)


def _close_offer_message(offer_id) -> None:
    transaction.on_commit(lambda: _enqueue_offer_task("close_offer_message", offer_id))


def _pending_offers_locked(order_ids, exclude_id=None) -> list[DispatchOffer]:
    ids = DispatchOfferOrder.objects.filter(order_id__in=order_ids, offer__status=DispatchOffer.Status.PENDING).values("offer_id")
    qs = DispatchOffer.objects.select_for_update().filter(pk__in=ids)
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    return list(qs)


def _withdraw(offers, reason_event: str = "offer.withdrawn") -> None:
    for off in offers:
        off.status = DispatchOffer.Status.SUPERSEDED
        off.responded_at = timezone.now()
        off.save(update_fields=["status", "responded_at", "updated_at"])
        realtime.send_on_commit(realtime.courier_group(off.courier_id), reason_event, {"offer_id": str(off.id)})
        _close_offer_message(off.id)


def accept_offer(offer_id, courier: User) -> list[Order]:
    """Atomically assign every order in the offer to ``courier``.

    Row locks on the orders guarantee that, when several couriers accept
    offers for the same order at once, exactly one succeeds.
    """
    failure: ServiceError | None = None
    accepted: list[Order] = []
    with transaction.atomic():
        offer = DispatchOffer.objects.select_for_update().filter(pk=offer_id, courier=courier).first()
        if offer is None:
            raise NotFound("Offer not found.")
        if offer.status != DispatchOffer.Status.PENDING:
            code = "ORDER_ALREADY_ASSIGNED" if offer.status == DispatchOffer.Status.SUPERSEDED else "OFFER_NOT_AVAILABLE"
            raise Conflict("This offer is no longer available.", code, details={"status": offer.status})
        profile = CourierProfile.objects.select_for_update().get(user=courier)
        if not profile.is_authorized:
            raise ServiceError("Courier is not authorized.", "COURIER_NOT_AUTHORIZED", status_code=403)
        if offer.kind == DispatchOffer.Kind.OFFER and not profile.is_online:
            raise Conflict("Go online to accept orders.", "COURIER_OFFLINE")

        if offer.expires_at <= timezone.now():
            offer.status = DispatchOffer.Status.EXPIRED
            offer.save(update_fields=["status", "updated_at"])
            failure = Conflict("This offer has expired.", "OFFER_EXPIRED")
        else:
            order_ids = list(offer.offer_orders.values_list("order_id", flat=True))
            orders = list(Order.objects.select_for_update().filter(pk__in=order_ids).order_by("pk"))
            expected = S.ASSIGNED if offer.kind == DispatchOffer.Kind.ASSIGNMENT else S.READY_FOR_DISPATCH
            ok = len(orders) == len(order_ids) and all(
                o.status == expected and (o.courier_id is None if expected == S.READY_FOR_DISPATCH else o.courier_id == courier.pk)
                for o in orders
            )
            if not ok:
                offer.status = DispatchOffer.Status.SUPERSEDED
                offer.responded_at = timezone.now()
                offer.save(update_fields=["status", "responded_at", "updated_at"])
                failure = Conflict("Another courier already took this order.", "ORDER_ALREADY_ASSIGNED")
            else:
                from apps.couriers.selectors import active_order_count, capacity_for

                capacity, max_orders = capacity_for(profile)
                active = active_order_count(courier.pk)
                if offer.kind == DispatchOffer.Kind.OFFER and active + len(orders) > max_orders:
                    raise Conflict("You have too many active orders.", "COURIER_AT_CAPACITY")
                for o in orders:
                    o.courier = courier
                    transition(o, S.ACCEPTED, courier, "Offer accepted" if offer.kind == DispatchOffer.Kind.OFFER else "Assignment accepted", extra_fields=["courier"])
                    payload = {"order_id": str(o.id), "order_number": o.order_number, "courier_id": str(courier.pk), "customer_id": str(o.customer_id), "batch": offer.is_batch}
                    emit_event("courier.accepted", aggregate_type="order", aggregate_id=o.id, payload=payload)
                    accepted.append(o)
                offer.status = DispatchOffer.Status.ACCEPTED
                offer.responded_at = timezone.now()
                offer.save(update_fields=["status", "responded_at", "updated_at"])
                _withdraw(_pending_offers_locked(order_ids, exclude_id=offer.pk))
    if failure:
        raise failure
    return accepted


def reject_offer(offer_id, courier: User, reason: str = "") -> DispatchOffer:
    with transaction.atomic():
        offer = DispatchOffer.objects.select_for_update().filter(pk=offer_id, courier=courier).first()
        if offer is None:
            raise NotFound("Offer not found.")
        if offer.status != DispatchOffer.Status.PENDING:
            raise Conflict("This offer is no longer pending.", "OFFER_NOT_AVAILABLE")
        offer.status = DispatchOffer.Status.REJECTED
        offer.responded_at = timezone.now()
        offer.reject_reason = reason[:255]
        offer.save(update_fields=["status", "responded_at", "reject_reason", "updated_at"])
        for link in offer.offer_orders.select_related("order"):
            _unassign_if_assigned(link.order.pk, courier, f"Assignment rejected: {reason}" if offer.kind == DispatchOffer.Kind.ASSIGNMENT else None)
            transaction.on_commit(lambda oid=link.order_id: _redispatch_if_idle(oid))
    return offer


def _unassign_if_assigned(order_id, courier, comment: str | None) -> None:
    if comment is None:
        return
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.status == S.ASSIGNED and order.courier_id == courier.pk:
        order.courier = None
        transition(order, S.READY_FOR_DISPATCH, courier, comment, extra_fields=["courier"])


def _redispatch_if_idle(order_id) -> None:
    if not DispatchOffer.objects.filter(offer_orders__order_id=order_id, status=DispatchOffer.Status.PENDING).exists():
        order = Order.objects.filter(pk=order_id, status=S.READY_FOR_DISPATCH, courier__isnull=True).first()
        if order:
            schedule_dispatch(order)


def admin_assign(order_id, courier_user_id, admin: User, comment: str = "") -> Order:
    """Manual assignment / reassignment by an administrator (override)."""
    s = SystemSettings.load()
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(pk=order_id).first()
        if order is None:
            raise NotFound("Order not found.")
        courier = User.objects.filter(pk=courier_user_id, role=Role.COURIER, is_active=True).select_related("courier_profile").first()
        if courier is None or not courier.courier_profile.is_authorized:
            raise ServiceError("Courier not found or not authorized.", "COURIER_NOT_AUTHORIZED")
        if order.courier_id == courier.pk and order.status in (S.ASSIGNED, S.ACCEPTED):
            return order
        if order.status in (S.ASSIGNED, S.ACCEPTED):
            previous = order.courier_id
            order.courier = None
            transition(order, S.READY_FOR_DISPATCH, admin, f"Reassigned by admin. {comment}".strip(), extra_fields=["courier"])
            from apps.notifications.services import notify_user

            realtime.send_on_commit(realtime.courier_group(previous), "order.unassigned", {"order_id": str(order.id), "order_number": order.order_number})
            notify_user(
                previous, "Buyurtma boshqa kuryerga berildi", f"{order.order_number} endi sizda emas.",
                type_="courier.order_unassigned", data={"order_id": str(order.id)},
            )
        elif order.status in (S.CONFIRMED, S.PREPARING):
            transition(order, S.READY_FOR_DISPATCH, admin, "Ready (manual assignment)")
        elif order.status != S.READY_FOR_DISPATCH:
            raise Conflict(f"Order in status {order.status} cannot be assigned.", "INVALID_ORDER_STATE")
        _withdraw(_pending_offers_locked([order.pk]))
        order.courier = courier
        transition(order, S.ASSIGNED, admin, comment or "Assigned by admin", extra_fields=["courier"])
        offer = DispatchOffer.objects.create(
            courier=courier, kind=DispatchOffer.Kind.ASSIGNMENT, created_by=admin,
            expires_at=timezone.now() + timedelta(seconds=s.assignment_accept_timeout_seconds),
        )
        DispatchOfferOrder.objects.create(offer=offer, order=order)
        emit_event("courier.assigned", aggregate_type="order", aggregate_id=order.id,
                   payload={"order_id": str(order.id), "order_number": order.order_number, "courier_id": str(courier.pk), "customer_id": str(order.customer_id), "manual": True})
        transaction.on_commit(lambda: publish_offer(offer.id))
    return order


def courier_release_order(order_id, courier: User, reason: str) -> Order:
    """Courier gives back an accepted order before pickup (e.g. vehicle issue)."""
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(pk=order_id, courier=courier).first()
        if order is None:
            raise NotFound("Order not found.")
        if order.status not in (S.ACCEPTED, S.ASSIGNED):
            raise Conflict("Only orders that are not picked up yet can be released.", "INVALID_ORDER_STATE")
        order.courier = None
        transition(order, S.READY_FOR_DISPATCH, courier, f"Released by courier: {reason}", extra_fields=["courier"])
        CourierProfile.objects.filter(user=courier).update(total_cancelled=models_F("total_cancelled") + 1)
        DispatchOffer.objects.filter(offer_orders__order=order, courier=courier, status=DispatchOffer.Status.ACCEPTED).update(status=DispatchOffer.Status.REJECTED, reject_reason=reason[:255])
        schedule_dispatch(order)
    return order


def models_F(name):
    from django.db.models import F

    return F(name)


def cancel_offers_for_order(order: Order) -> None:
    _withdraw(_pending_offers_locked([order.pk]))


def courier_went_offline(user: User) -> None:
    """Expire pending offers; apply the configured policy to active orders."""
    pending = list(DispatchOffer.objects.select_for_update().filter(courier=user, status=DispatchOffer.Status.PENDING))
    for off in pending:
        off.status = DispatchOffer.Status.EXPIRED
        off.save(update_fields=["status", "updated_at"])
        _close_offer_message(off.id)
        for link in off.offer_orders.all():
            if off.kind == DispatchOffer.Kind.ASSIGNMENT:
                _unassign_if_assigned(link.order_id, user, "Courier went offline")
            transaction.on_commit(lambda oid=link.order_id: _redispatch_if_idle(oid))
    if SystemSettings.load().offline_active_order_policy == SystemSettings.OfflinePolicy.REASSIGN:
        for order in Order.objects.select_for_update().filter(courier=user, status=S.ACCEPTED):
            order.courier = None
            transition(order, S.READY_FOR_DISPATCH, None, "Courier went offline: reassigning", extra_fields=["courier"])
            schedule_dispatch(order)


def expire_offers() -> int:
    """Expire overdue offers and give the orders back to the dispatcher."""
    now = timezone.now()
    n = 0
    for offer_id in list(DispatchOffer.objects.filter(status=DispatchOffer.Status.PENDING, expires_at__lte=now).values_list("id", flat=True)[:500]):
        with transaction.atomic():
            offer = DispatchOffer.objects.select_for_update(skip_locked=True).filter(pk=offer_id, status=DispatchOffer.Status.PENDING).first()
            if offer is None:
                continue
            offer.status = DispatchOffer.Status.EXPIRED
            offer.save(update_fields=["status", "updated_at"])
            realtime.send_on_commit(realtime.courier_group(offer.courier_id), "offer.expired", {"offer_id": str(offer.id)})
            _close_offer_message(offer.id)
            for link in offer.offer_orders.all():
                if offer.kind == DispatchOffer.Kind.ASSIGNMENT:
                    _unassign_if_assigned(link.order_id, offer.courier, "Courier did not accept in time")
                transaction.on_commit(lambda oid=link.order_id: _redispatch_if_idle(oid))
            n += 1
    return n
