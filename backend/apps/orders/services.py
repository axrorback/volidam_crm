from __future__ import annotations

import logging
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role
from apps.addresses.models import Address
from apps.cart.models import Cart
from apps.cart.services import price_cart
from apps.common import realtime
from apps.common.exceptions import Forbidden, NotFound, ServiceError
from apps.common.geo import haversine_m, make_point
from apps.common.models import SystemSettings
from apps.events.outbox import emit_event
from apps.inventory import services as inventory

from .models import (
    Order,
    OrderItem,
    OrderNumberSequence,
    OrderStatus,
    OrderStatusHistory,
    PaymentMethod,
    PaymentStatus,
)
from .state_machine import ADMIN_CANCELLABLE, CUSTOMER_CANCELLABLE, assert_transition

logger = logging.getLogger(__name__)

S = OrderStatus


def next_order_number(now=None) -> str:
    """Atomic, gap-tolerant, collision-free order number: VLDM-26-001."""
    now = now or timezone.localtime()
    period = now.strftime("%y")
    OrderNumberSequence.objects.get_or_create(period=period)
    seq = OrderNumberSequence.objects.select_for_update().get(period=period)
    seq.last_value += 1
    seq.save(update_fields=["last_value"])
    return f"VLDM-{period}-{seq.last_value:03d}"


def _status_payload(order: Order, previous: str) -> dict:
    return {
        "order_id": str(order.id),
        "order_number": order.order_number,
        "customer_id": str(order.customer_id),
        "courier_id": str(order.courier_id) if order.courier_id else None,
        "previous_status": previous,
        "new_status": order.status,
        "payment_status": order.payment_status,
    }


def transition(order: Order, new_status: str, actor=None, comment: str = "", *, extra_fields: list[str] | None = None) -> Order:
    """The only place where ``Order.status`` changes. Caller must hold a row lock."""
    previous = order.status
    assert_transition(previous, new_status)
    now = timezone.now()
    order.status = new_status
    fields = {"status", "updated_at", *(extra_fields or [])}
    stamp = {
        S.ASSIGNED: "assigned_at", S.ACCEPTED: "accepted_at", S.PICKED_UP: "picked_up_at",
        S.DELIVERED: "delivered_at", S.CANCELLED: "cancelled_at",
    }.get(new_status)
    if stamp:
        setattr(order, stamp, now)
        fields.add(stamp)
    order.save(update_fields=list(fields))
    OrderStatusHistory.objects.create(
        order=order, previous_status=previous, new_status=new_status,
        actor=actor if actor is not None and getattr(actor, "pk", None) else None,
        actor_role=getattr(actor, "role", "SYSTEM") if actor else "SYSTEM", comment=comment[:500],
    )
    payload = _status_payload(order, previous)
    emit_event("order.status_changed", aggregate_type="order", aggregate_id=order.id, payload=payload)
    realtime.send_on_commit(realtime.order_group(order.id), "order.status", payload)
    realtime.send_on_commit(realtime.user_group(order.customer_id), "order.status", payload)
    realtime.send_on_commit(realtime.ADMIN_LIVE_GROUP, "order.status", payload)
    if order.courier_id:
        realtime.send_on_commit(realtime.courier_group(order.courier_id), "order.status", payload)
    return order


def lock_order(order_id) -> Order:
    order = Order.objects.select_for_update().filter(pk=order_id).first()
    if order is None:
        raise NotFound("Order not found.")
    return order


def _after_confirmed(order: Order, actor=None) -> None:
    if SystemSettings.load().auto_ready_for_dispatch:
        transition(order, S.READY_FOR_DISPATCH, actor, "Auto ready for dispatch")
        schedule_dispatch(order)


def schedule_dispatch(order: Order) -> None:
    def run():
        from apps.dispatch.tasks import dispatch_order

        try:
            dispatch_order.delay(str(order.id))
        except Exception:  # broker down: the periodic sweep will pick it up
            logger.warning("Could not enqueue dispatch", extra={"order_number": order.order_number}, exc_info=True)

    transaction.on_commit(run)


def preview_checkout(user, address_id, current_lat=None, current_lng=None) -> dict:
    address = Address.objects.filter(id=address_id, customer=user, is_deleted=False).first()
    if address is None:
        raise NotFound("Address not found.", "ADDRESS_NOT_FOUND")
    summary = price_cart(Cart.objects.get_or_create(user=user)[0])
    distance = None
    if current_lat is not None and current_lng is not None:
        distance = round(haversine_m(current_lat, current_lng, address.latitude, address.longitude), 1)
    return {"address": address.snapshot(), "distance_from_current_m": distance, "summary": summary}


def checkout(
    user,
    *,
    address_id,
    payment_method: str,
    address_confirmed: bool,
    notes: str = "",
    current_latitude: float | None = None,
    current_longitude: float | None = None,
) -> Order:
    if not address_confirmed:
        raise ServiceError("Please confirm the delivery address.", "ADDRESS_NOT_CONFIRMED")
    if payment_method not in PaymentMethod.values:
        raise ServiceError("Unsupported payment method.", "INVALID_PAYMENT_METHOD")
    from apps.payments.services import click_available, create_payment_for_order

    if payment_method == PaymentMethod.CLICK and not click_available():
        raise ServiceError("Click payments are not configured.", "CLICK_NOT_CONFIGURED", status_code=503)
    with transaction.atomic():
        cart = Cart.objects.select_for_update().filter(user=user).first()
        if cart is None or not cart.items.exists():
            raise ServiceError("Your cart is empty.", "CART_EMPTY")
        address = Address.objects.filter(id=address_id, customer=user, is_deleted=False).first()
        if address is None:
            raise NotFound("Address not found.", "ADDRESS_NOT_FOUND")
        summary = price_cart(cart)
        if not summary.is_valid:
            raise ServiceError(
                "Some items in your cart changed. Review the cart and try again.", "CART_INVALID",
                status_code=409, details={"issues": summary.issues},
            )
        checkout_point = distance = None
        if current_latitude is not None and current_longitude is not None:
            checkout_point = make_point(current_latitude, current_longitude)
            distance = haversine_m(current_latitude, current_longitude, address.latitude, address.longitude)

        settings_obj = SystemSettings.load()
        order = Order(
            order_number=next_order_number(),
            customer=user,
            delivery_address=address.snapshot(),
            delivery_location=address.location,
            address_confirmed_at=timezone.now(),
            checkout_location=checkout_point,
            checkout_distance_m=distance,
            subtotal=summary.subtotal,
            discount=summary.discount,
            delivery_fee=summary.delivery_fee,
            total_amount=summary.total,
            currency=settings_obj.currency,
            total_volume_liters=summary.total_volume_liters,
            payment_method=payment_method,
            payment_status=PaymentStatus.UNPAID if payment_method == PaymentMethod.CASH else PaymentStatus.PENDING,
            status=S.PENDING_PAYMENT,
            notes=notes[:500],
        )
        order.warehouse = inventory.choose_warehouse([line.item for line in summary.lines], address.location)
        order.save()
        OrderItem.objects.bulk_create(
            [
                OrderItem(
                    order=order, product=line.product, product_name=line.product.name, sku=line.product.sku,
                    volume_liters=line.product.volume_liters, unit_price=line.unit_price,
                    original_unit_price=line.original_unit_price, quantity=line.item.quantity, total_price=line.line_total,
                )
                for line in summary.lines
            ]
        )
        OrderStatusHistory.objects.create(order=order, new_status=S.PENDING_PAYMENT, actor=user, actor_role=user.role, comment="Order created")
        inventory.reserve_for_order(order)
        create_payment_for_order(order)
        cart.items.all().delete()
        emit_event(
            "order.created", aggregate_type="order", aggregate_id=order.id,
            payload={
                "order_id": str(order.id), "order_number": order.order_number, "customer_id": str(user.id),
                "total_amount": str(order.total_amount), "payment_method": payment_method,
            },
        )
        realtime.send_on_commit(realtime.ADMIN_LIVE_GROUP, "order.created", {"order_id": str(order.id), "order_number": order.order_number})
        if payment_method == PaymentMethod.CASH:
            transition(order, S.CONFIRMED, None, "Cash order confirmed")
            _after_confirmed(order)
    return order


def confirm_after_payment(order: Order) -> None:
    """Called by the payment service (inside its transaction) after a verified payment."""
    if order.status == S.PENDING_PAYMENT:
        transition(order, S.CONFIRMED, None, "Payment confirmed")
        _after_confirmed(order)


def cancel_order(order_id, actor, reason: str = "") -> Order:
    from apps.payments.services import handle_order_cancellation

    with transaction.atomic():
        order = lock_order(order_id)
        if actor.role == Role.CUSTOMER:
            if order.customer_id != actor.pk:
                raise NotFound("Order not found.")
            allowed = CUSTOMER_CANCELLABLE
        elif actor.role in Role.staff_roles():
            allowed = ADMIN_CANCELLABLE
        else:
            raise Forbidden()
        if order.status not in allowed:
            raise ServiceError("This order can no longer be cancelled.", "CANCELLATION_NOT_ALLOWED", status_code=409)
        previous_courier = order.courier_id
        order.cancel_reason = reason[:255]
        transition(order, S.CANCELLED, actor, reason or "Cancelled", extra_fields=["cancel_reason"])
        inventory.release_for_order(order, actor=actor)
        handle_order_cancellation(order, actor)
        from apps.dispatch.services import cancel_offers_for_order

        cancel_offers_for_order(order)
        if previous_courier:
            from apps.notifications.services import notify_user

            realtime.send_on_commit(realtime.courier_group(previous_courier), "order.cancelled", {"order_id": str(order.id), "order_number": order.order_number})
            notify_user(
                previous_courier, "Buyurtma bekor qilindi", f"{order.order_number} endi yetkazilmaydi.",
                type_="courier.order_cancelled", data={"order_id": str(order.id)},
            )
        emit_event("order.cancelled", aggregate_type="order", aggregate_id=order.id, payload={"order_id": str(order.id), "order_number": order.order_number, "reason": reason})
    return order


def set_preparing(order_id, actor) -> Order:
    with transaction.atomic():
        order = lock_order(order_id)
        return transition(order, S.PREPARING, actor)


def set_ready(order_id, actor) -> Order:
    with transaction.atomic():
        order = lock_order(order_id)
        transition(order, S.READY_FOR_DISPATCH, actor)
        schedule_dispatch(order)
        return order


def mark_returned(order_id, actor) -> Order:
    with transaction.atomic():
        order = lock_order(order_id)
        transition(order, S.RETURNED, actor, "Goods returned to warehouse")
        if order.picked_up_at:
            inventory.return_for_order(order, actor=actor)
        else:
            inventory.release_for_order(order, actor=actor)
        from apps.payments.services import handle_order_cancellation

        handle_order_cancellation(order, actor)
    return order


def amount_breakdown(order: Order) -> dict:
    return {
        "subtotal": order.subtotal, "discount": order.discount, "delivery_fee": order.delivery_fee,
        "total_amount": order.total_amount, "currency": order.currency,
    }


ZERO = Decimal("0")
