from __future__ import annotations

import logging
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.common import realtime
from apps.common.exceptions import Conflict, Forbidden, NotFound, ServiceError
from apps.events.outbox import emit_event
from apps.orders.models import Order, OrderStatus, PaymentMethod, PaymentStatus
from integrations.click_api import GatewayError, GatewayNotConfigured, PaymentRequest, get_gateway

from .balance import forgive_refunded_debt
from .models import Payment, PaymentEvent

logger = logging.getLogger(__name__)


def set_payment_status(payment: Payment, new_status: str, event: str, actor=None, data: dict | None = None, fields=()) -> None:
    previous = payment.status
    payment.status = new_status
    payment.save(update_fields=["status", "updated_at", *fields])
    PaymentEvent.objects.create(
        payment=payment, event=event, previous_status=previous, new_status=new_status,
        actor=actor if getattr(actor, "pk", None) else None, data=data or {},
    )
    Order.objects.filter(pk=payment.order_id).update(payment_status=new_status, updated_at=timezone.now())
    payment.order.payment_status = new_status


def payment_payload(payment: Payment, **extra) -> dict:
    order = payment.order
    return {
        "payment_id": str(payment.id), "order_id": str(order.id), "order_number": order.order_number,
        "customer_id": str(order.customer_id), "method": payment.method, "amount": str(payment.amount),
        "status": payment.status, **extra,
    }


def create_payment_for_order(order: Order) -> Payment:
    payment = Payment.objects.create(
        order=order, method=order.payment_method, amount=order.total_amount, currency=order.currency,
        status=PaymentStatus.UNPAID if order.payment_method == PaymentMethod.CASH else PaymentStatus.PENDING,
    )
    PaymentEvent.objects.create(payment=payment, event="created", new_status=payment.status)
    if payment.method == PaymentMethod.CLICK:
        emit_event("payment.initiated", aggregate_type="payment", aggregate_id=payment.id, payload=payment_payload(payment))
    return payment


def active_payment(order: Order) -> Payment | None:
    return order.payments.filter(is_active=True).first()


def click_available() -> bool:
    return get_gateway().is_available


def start_click_payment(order: Order, user) -> dict:
    """Create the payment in the external Click API once and return its URL.

    The HTTP call runs outside any DB transaction. A repeated call returns the
    stored URL, so a customer who reopens the order never gets a second payment.
    """
    if order.customer_id != user.pk:
        raise NotFound("Order not found.")
    if order.payment_method != PaymentMethod.CLICK:
        raise ServiceError("This order is not paid with Click.", "NOT_CLICK_ORDER")
    if order.status != OrderStatus.PENDING_PAYMENT:
        raise Conflict("This order is not awaiting payment.", "ORDER_NOT_PAYABLE")
    payment = active_payment(order)
    if payment is None or payment.status not in (PaymentStatus.PENDING, PaymentStatus.FAILED):
        raise Conflict("Payment is not payable.", "PAYMENT_NOT_PAYABLE")
    if payment.payment_url:
        return _click_response(payment)

    lock = f"click-create:{payment.pk}"
    if not cache.add(lock, 1, 60):
        raise Conflict("The payment is already being created.", "PAYMENT_IN_PROGRESS")
    try:
        payment.refresh_from_db()  # another request may have finished before the lock was taken
        if not payment.payment_url:
            _create_click_payment(payment, order)
    finally:
        cache.delete(lock)
    return _click_response(payment)


def _click_response(payment: Payment) -> dict:
    return {"payment_id": str(payment.id), "amount": str(payment.amount), "payment_url": payment.payment_url}


def _create_click_payment(payment: Payment, order: Order) -> None:
    request = PaymentRequest(
        amount=payment.amount, return_url=settings.CLICK_RETURN_URL,
        external_service_id=str(order.pk),  # comes back as order_account in the paid event
    )
    try:
        session = get_gateway().create_payment(request)
    except GatewayNotConfigured as exc:
        raise ServiceError("Click payments are not configured.", "CLICK_NOT_CONFIGURED", status_code=503) from exc
    except GatewayError as exc:
        logger.warning("Click payment creation failed", extra={"order_id": str(order.pk)}, exc_info=True)
        PaymentEvent.objects.create(payment=payment, event="click.create_failed", data={"error": type(exc).__name__})
        raise ServiceError("Click is temporarily unavailable.", "CLICK_UNAVAILABLE", status_code=503) from exc
    payment.external_service_id = request.external_service_id
    payment.payment_url = session.payment_url
    payment.provider_response = session.raw
    payment.save(update_fields=["external_service_id", "payment_url", "provider_response", "updated_at"])
    PaymentEvent.objects.create(payment=payment, event="click.created")


# ---------------------------------------------------------------------------
# Cash
# ---------------------------------------------------------------------------

def confirm_cash_collection(order_id, courier, amount: Decimal) -> Payment:
    """Record the cash the courier really took. It may be less or more than the order total:
    the difference goes to the customer's balance on delivery, and until then it can be corrected."""
    amount = Decimal(amount).quantize(Decimal("0.01"))
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(pk=order_id, courier=courier).first()
        if order is None:
            raise NotFound("Order not found.")
        if order.payment_method != PaymentMethod.CASH:
            raise Forbidden("Only cash payments can be confirmed by couriers.", "NOT_CASH_ORDER")
        if order.status not in (OrderStatus.PICKED_UP, OrderStatus.ON_THE_WAY):
            raise Conflict("Cash can be confirmed only during delivery.", "INVALID_ORDER_STATE")
        payment = Payment.objects.select_for_update().get(order=order, is_active=True)
        if payment.status == PaymentStatus.PAID:
            if payment.collected_amount != amount:
                previous, payment.collected_amount = payment.collected_amount, amount
                set_payment_status(payment, PaymentStatus.PAID, "cash.corrected", actor=courier,
                                   data={"amount": str(amount), "previous": str(previous)}, fields=["collected_amount"])
            return payment
        payment.collected_by = courier
        payment.collected_amount = amount
        payment.paid_at = timezone.now()
        set_payment_status(payment, PaymentStatus.PAID, "cash.collected", actor=courier,
                    data={"amount": str(amount)}, fields=["collected_by", "collected_amount", "paid_at"])
        emit_event("payment.succeeded", aggregate_type="payment", aggregate_id=payment.id, payload=payment_payload(payment, collected_by=str(courier.pk), collected_amount=str(amount)))
        realtime.send_on_commit(realtime.ADMIN_LIVE_GROUP, "payment.succeeded", payment_payload(payment))
    return payment


# ---------------------------------------------------------------------------
# Cancellation / refunds
# ---------------------------------------------------------------------------

def handle_order_cancellation(order: Order, actor=None) -> None:
    payment = Payment.objects.select_for_update().filter(order=order, is_active=True).first()
    if payment is None:
        return
    if payment.status == PaymentStatus.PAID:
        if payment.method == PaymentMethod.CLICK:
            # The Click API contract has no refund call yet: an admin returns the money by hand.
            set_payment_status(payment, PaymentStatus.REFUND_PENDING, "refund.requested", actor=actor)
        # Cash that was collected for an order that later returned: admin refunds manually.
        elif order.status == OrderStatus.RETURNED:
            set_payment_status(payment, PaymentStatus.REFUND_PENDING, "refund.requested", actor=actor)
    elif payment.status in (PaymentStatus.UNPAID, PaymentStatus.PENDING, PaymentStatus.FAILED):
        set_payment_status(payment, PaymentStatus.CANCELLED, "cancelled", actor=actor)


def _refundable(payment: Payment) -> Decimal:
    """Cash is returned as it was taken. What was paid above a delivered order stays on the customer's balance."""
    if payment.collected_amount is None:
        return payment.amount
    if payment.order.status == OrderStatus.DELIVERED:
        return min(payment.collected_amount, payment.amount)
    return payment.collected_amount


def request_refund(payment_id, actor, reason: str = "", manual: bool = False) -> Payment:
    with transaction.atomic():
        payment = Payment.objects.select_for_update().select_related("order").filter(pk=payment_id).first()
        if payment is None:
            raise NotFound("Payment not found.")
        if payment.status not in (PaymentStatus.PAID, PaymentStatus.REFUND_PENDING):
            raise Conflict("Only paid payments can be refunded.", "NOT_REFUNDABLE")
        if payment.method == PaymentMethod.CASH or manual:
            payment.refunded_at = timezone.now()
            payment.refund_amount = _refundable(payment)
            set_payment_status(payment, PaymentStatus.REFUNDED, "refund.manual", actor=actor, data={"reason": reason},
                        fields=["refunded_at", "refund_amount"])
            forgive_refunded_debt(payment, actor)
            emit_event("payment.refunded", aggregate_type="payment", aggregate_id=payment.id, payload=payment_payload(payment, manual=True))
            return payment
        if payment.status == PaymentStatus.PAID:
            set_payment_status(payment, PaymentStatus.REFUND_PENDING, "refund.requested", actor=actor, data={"reason": reason})
    return payment
