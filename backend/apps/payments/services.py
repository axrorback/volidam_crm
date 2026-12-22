from __future__ import annotations

import logging
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.common import realtime
from apps.common.exceptions import Conflict, Forbidden, NotFound, ServiceError
from apps.events.outbox import emit_event
from apps.orders.models import Order, OrderStatus, PaymentMethod, PaymentStatus

from . import click
from .models import ClickTransaction, Payment, PaymentEvent

logger = logging.getLogger(__name__)


def _set_status(payment: Payment, new_status: str, event: str, actor=None, data: dict | None = None, fields=()) -> None:
    previous = payment.status
    payment.status = new_status
    payment.save(update_fields=["status", "updated_at", *fields])
    PaymentEvent.objects.create(
        payment=payment, event=event, previous_status=previous, new_status=new_status,
        actor=actor if getattr(actor, "pk", None) else None, data=data or {},
    )
    Order.objects.filter(pk=payment.order_id).update(payment_status=new_status, updated_at=timezone.now())
    payment.order.payment_status = new_status


def _payload(payment: Payment, **extra) -> dict:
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
        emit_event("payment.initiated", aggregate_type="payment", aggregate_id=payment.id, payload=_payload(payment))
    return payment


def active_payment(order: Order) -> Payment | None:
    return order.payments.filter(is_active=True).first()


def click_payment_link(order: Order, user) -> dict:
    if order.customer_id != user.pk:
        raise NotFound("Order not found.")
    if order.payment_method != PaymentMethod.CLICK:
        raise ServiceError("This order is not paid with Click.", "NOT_CLICK_ORDER")
    if order.status != OrderStatus.PENDING_PAYMENT:
        raise Conflict("This order is not awaiting payment.", "ORDER_NOT_PAYABLE")
    if not click.is_configured():
        raise ServiceError("Click payments are not configured.", "CLICK_NOT_CONFIGURED", status_code=503)
    payment = active_payment(order)
    if payment is None or payment.status not in (PaymentStatus.PENDING, PaymentStatus.FAILED):
        raise Conflict("Payment is not payable.", "PAYMENT_NOT_PAYABLE")
    return {
        "payment_id": str(payment.id),
        "merchant_trans_id": payment.merchant_trans_id,
        "amount": str(payment.amount),
        "payment_url": click.payment_url(merchant_trans_id=payment.merchant_trans_id, amount=payment.amount),
    }


# ---------------------------------------------------------------------------
# Click callbacks (server-to-server). Return dicts in Click's response format.
# ---------------------------------------------------------------------------

def _click_error(p: dict, code: int, **extra) -> dict:
    return {
        "click_trans_id": p.get("click_trans_id"),
        "merchant_trans_id": p.get("merchant_trans_id"),
        "error": code,
        "error_note": click.ERROR_NOTES.get(code, "Error"),
        **extra,
    }


def _validate_common(p: dict, fields: tuple[str, ...], complete: bool) -> int | None:
    if any(p.get(f) in (None, "") for f in fields if f != "error_note"):
        return click.BAD_REQUEST
    if not click.verify_signature(p, complete):
        return click.SIGN_CHECK_FAILED
    if str(p["service_id"]) != str(click.settings.CLICK_SERVICE_ID):
        return click.BAD_REQUEST
    expected_action = click.ACTION_COMPLETE if complete else click.ACTION_PREPARE
    try:
        if int(p["action"]) != expected_action:
            return click.ACTION_NOT_FOUND
        int(p["click_trans_id"])
    except (TypeError, ValueError):
        return click.BAD_REQUEST
    return None


def click_prepare(p: dict) -> dict:
    err = _validate_common(p, click.PREPARE_FIELDS, complete=False)
    if err is not None:
        return _click_error(p, err)
    amount = click.parse_amount(p["amount"])
    with transaction.atomic():
        payment = Payment.objects.select_for_update().select_related("order").filter(merchant_trans_id=p["merchant_trans_id"]).first()
        if payment is None or payment.method != PaymentMethod.CLICK:
            return _click_error(p, click.USER_NOT_FOUND)
        PaymentEvent.objects.create(payment=payment, event="click.prepare", data={k: v for k, v in p.items() if k != "sign_string"})
        if payment.status == PaymentStatus.PAID:
            return _click_error(p, click.ALREADY_PAID)
        if payment.status in (PaymentStatus.CANCELLED, PaymentStatus.REFUNDED, PaymentStatus.REFUND_PENDING) or payment.order.status == OrderStatus.CANCELLED:
            return _click_error(p, click.TRANSACTION_CANCELLED)
        if amount is None or amount != payment.amount:
            return _click_error(p, click.INCORRECT_AMOUNT)

        existing = ClickTransaction.objects.filter(click_trans_id=int(p["click_trans_id"])).first()
        if existing:  # retried prepare: idempotent
            if existing.payment_id != payment.id:
                return _click_error(p, click.BAD_REQUEST)
            if existing.state == ClickTransaction.State.CANCELLED:
                return _click_error(p, click.TRANSACTION_CANCELLED)
            return _click_error(p, click.SUCCESS, merchant_prepare_id=existing.id)
        try:
            with transaction.atomic():
                tx = ClickTransaction.objects.create(
                    payment=payment, click_trans_id=int(p["click_trans_id"]),
                    click_paydoc_id=int(p["click_paydoc_id"]) if str(p["click_paydoc_id"]).isdigit() else None,
                    service_id=int(p["service_id"]), amount=amount,
                )
        except IntegrityError:
            return _click_error(p, click.BAD_REQUEST)
    return _click_error(p, click.SUCCESS, merchant_prepare_id=tx.id)


def click_complete(p: dict) -> dict:
    err = _validate_common(p, click.COMPLETE_FIELDS, complete=True)
    if err is not None:
        return _click_error(p, err)
    amount = click.parse_amount(p["amount"])
    try:
        prepare_id = int(p["merchant_prepare_id"])
        click_error = int(p.get("error") or 0)
    except (TypeError, ValueError):
        return _click_error(p, click.BAD_REQUEST)

    with transaction.atomic():
        tx = ClickTransaction.objects.select_for_update().filter(id=prepare_id).first()
        if tx is None:
            return _click_error(p, click.TRANSACTION_NOT_FOUND)
        payment = Payment.objects.select_for_update().select_related("order").get(pk=tx.payment_id)
        PaymentEvent.objects.create(payment=payment, event="click.complete", data={k: v for k, v in p.items() if k != "sign_string"})
        if tx.click_trans_id != int(p["click_trans_id"]) or payment.merchant_trans_id != p["merchant_trans_id"]:
            return _click_error(p, click.TRANSACTION_NOT_FOUND)
        if tx.state == ClickTransaction.State.CONFIRMED or payment.status == PaymentStatus.PAID:
            # Never credit twice. Duplicate callbacks get "already paid".
            return _click_error(p, click.ALREADY_PAID, merchant_confirm_id=tx.id)
        if tx.state == ClickTransaction.State.CANCELLED:
            return _click_error(p, click.TRANSACTION_CANCELLED)
        if amount is None or amount != payment.amount or amount != tx.amount:
            return _click_error(p, click.INCORRECT_AMOUNT)

        order = Order.objects.select_for_update().get(pk=payment.order_id)
        if click_error < 0:
            tx.state = ClickTransaction.State.CANCELLED
            tx.error_code = click_error
            tx.cancelled_at = timezone.now()
            tx.save(update_fields=["state", "error_code", "cancelled_at"])
            payment.failure_reason = f"Click error {click_error}: {p.get('error_note', '')}"[:255]
            _set_status(payment, PaymentStatus.FAILED, "click.failed", data={"error": click_error}, fields=["failure_reason"])
            emit_event("payment.failed", aggregate_type="payment", aggregate_id=payment.id, payload=_payload(payment, reason=payment.failure_reason))
            return _click_error(p, click.TRANSACTION_CANCELLED)

        if order.status == OrderStatus.CANCELLED:
            tx.state = ClickTransaction.State.CANCELLED
            tx.cancelled_at = timezone.now()
            tx.save(update_fields=["state", "cancelled_at"])
            return _click_error(p, click.TRANSACTION_CANCELLED)

        tx.state = ClickTransaction.State.CONFIRMED
        tx.confirmed_at = timezone.now()
        tx.save(update_fields=["state", "confirmed_at"])
        payment.provider_trans_id = str(tx.click_trans_id)
        payment.provider_payment_id = str(tx.click_paydoc_id or "")
        payment.paid_at = timezone.now()
        _set_status(payment, PaymentStatus.PAID, "click.paid", data={"click_trans_id": tx.click_trans_id},
                    fields=["provider_trans_id", "provider_payment_id", "paid_at"])
        emit_event("payment.succeeded", aggregate_type="payment", aggregate_id=payment.id, payload=_payload(payment))
        realtime.send_on_commit(realtime.ADMIN_LIVE_GROUP, "payment.succeeded", _payload(payment))
        realtime.send_on_commit(realtime.order_group(order.id), "payment.succeeded", _payload(payment))

        from apps.orders.services import confirm_after_payment

        confirm_after_payment(order)
    return _click_error(p, click.SUCCESS, merchant_confirm_id=tx.id)


# ---------------------------------------------------------------------------
# Cash
# ---------------------------------------------------------------------------

def confirm_cash_collection(order_id, courier, amount: Decimal) -> Payment:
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
            return payment  # idempotent
        if Decimal(amount).quantize(Decimal("0.01")) != payment.amount:
            raise ServiceError(
                "Collected amount does not match the order total.", "AMOUNT_MISMATCH",
                details={"expected": str(payment.amount), "received": str(amount)},
            )
        payment.collected_by = courier
        payment.collected_amount = payment.amount
        payment.paid_at = timezone.now()
        _set_status(payment, PaymentStatus.PAID, "cash.collected", actor=courier,
                    data={"amount": str(amount)}, fields=["collected_by", "collected_amount", "paid_at"])
        emit_event("payment.succeeded", aggregate_type="payment", aggregate_id=payment.id, payload=_payload(payment, collected_by=str(courier.pk)))
        realtime.send_on_commit(realtime.ADMIN_LIVE_GROUP, "payment.succeeded", _payload(payment))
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
            _set_status(payment, PaymentStatus.REFUND_PENDING, "refund.requested", actor=actor)
            transaction.on_commit(lambda pid=payment.id: _enqueue_refund(pid))
        # Cash that was collected for an order that later returned: admin refunds manually.
        elif order.status == OrderStatus.RETURNED:
            _set_status(payment, PaymentStatus.REFUND_PENDING, "refund.requested", actor=actor)
    elif payment.status in (PaymentStatus.UNPAID, PaymentStatus.PENDING, PaymentStatus.FAILED):
        _set_status(payment, PaymentStatus.CANCELLED, "cancelled", actor=actor)


def _enqueue_refund(payment_id) -> None:
    from .tasks import process_click_refund

    try:
        process_click_refund.delay(str(payment_id))
    except Exception:
        logger.warning("Refund task enqueue failed", exc_info=True)


def request_refund(payment_id, actor, reason: str = "", manual: bool = False) -> Payment:
    with transaction.atomic():
        payment = Payment.objects.select_for_update().select_related("order").filter(pk=payment_id).first()
        if payment is None:
            raise NotFound("Payment not found.")
        if payment.status not in (PaymentStatus.PAID, PaymentStatus.REFUND_PENDING):
            raise Conflict("Only paid payments can be refunded.", "NOT_REFUNDABLE")
        if payment.method == PaymentMethod.CASH or manual:
            payment.refunded_at = timezone.now()
            payment.refund_amount = payment.amount
            _set_status(payment, PaymentStatus.REFUNDED, "refund.manual", actor=actor, data={"reason": reason},
                        fields=["refunded_at", "refund_amount"])
            emit_event("payment.refunded", aggregate_type="payment", aggregate_id=payment.id, payload=_payload(payment, manual=True))
            return payment
        if payment.status == PaymentStatus.PAID:
            _set_status(payment, PaymentStatus.REFUND_PENDING, "refund.requested", actor=actor, data={"reason": reason})
        transaction.on_commit(lambda pid=payment.id: _enqueue_refund(pid))
    return payment


def execute_click_refund(payment_id) -> Payment:
    with transaction.atomic():
        payment = Payment.objects.select_for_update().select_related("order").get(pk=payment_id)
        if payment.status != PaymentStatus.REFUND_PENDING:
            return payment
        if not (click.is_configured() and click.settings.CLICK_MERCHANT_USER_ID and payment.provider_payment_id):
            PaymentEvent.objects.create(payment=payment, event="refund.awaiting_manual", data={"reason": "Click merchant API not configured"})
            return payment
        try:
            result = click.ClickMerchantAPI().reverse_payment(payment.provider_payment_id)
        except Exception as exc:
            PaymentEvent.objects.create(payment=payment, event="refund.error", data={"error": type(exc).__name__})
            raise
        if int(result.get("error_code", -1)) != 0:
            PaymentEvent.objects.create(payment=payment, event="refund.rejected", data={"result": result})
            return payment
        payment.refunded_at = timezone.now()
        payment.refund_amount = payment.amount
        _set_status(payment, PaymentStatus.REFUNDED, "refund.completed", data={"result": result}, fields=["refunded_at", "refund_amount"])
        emit_event("payment.refunded", aggregate_type="payment", aggregate_id=payment.id, payload=_payload(payment))
    return payment
