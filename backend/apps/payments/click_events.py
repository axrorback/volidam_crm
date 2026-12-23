"""Applies ``payment.click`` events to payments and orders.

This is the only place where a Click payment becomes PAID. The customer's
return from the payment page never changes any status.
"""

from __future__ import annotations

import logging
import uuid
from enum import StrEnum

from django.db import transaction
from django.utils import timezone

from apps.common import realtime
from apps.events.models import DeadLetterEvent, ProcessedEvent
from apps.events.outbox import emit_event
from apps.events.registry import dead_letter
from apps.orders.models import Order, PaymentMethod, PaymentStatus
from integrations.kafka.payment_events import InvalidPaymentEvent, PaymentPaidEvent, decode, parse
from integrations.kafka.runner import Message, PermanentError, coordinates

from .models import Payment
from .services import payment_payload, set_payment_status

logger = logging.getLogger(__name__)

CONSUMER = "payment.click"


class Outcome(StrEnum):
    PAID = "paid"
    DUPLICATE = "duplicate"
    REFUND_PENDING = "refund_pending"
    NOT_OURS = "not_ours"


def handle_message(msg: Message) -> None:
    """Kafka entry point. Returns only after the DB transaction is committed."""
    try:
        event = parse(decode(msg.value()))
    except InvalidPaymentEvent as exc:
        raise PermanentError(exc.code, str(exc)) from exc
    context = {"order_id": event.order_id, "order_account": event.order_account, "event_id": str(event.event_id), **coordinates(msg)}
    outcome = apply_paid_event(event)
    logger.info("payment.click event processed: %s", outcome, extra=context)


def dead_letter_message(msg: Message, code: str, error: str) -> None:
    raw = (msg.value() or b"").decode(errors="replace")
    try:
        data = decode(raw)
    except InvalidPaymentEvent:
        data = {}
    _store_dead_letter(data, raw, coordinates(msg), code, error)


def _store_dead_letter(data: dict, raw: str, where: dict, code: str, error: str) -> None:
    from apps.notifications.services import notify_admins

    order_id = str(data.get("order_id", ""))[:64]
    record = dead_letter(
        # NUL cannot be stored in a PostgreSQL JSON column.
        CONSUMER, {"event_type": str(data.get("event", ""))[:64], "raw": raw.replace("\x00", "\ufffd"), "source": where, "code": code},
        f"{code}: {error}",
    )
    logger.error("payment.click event dead-lettered", extra={"order_id": order_id, "dead_letter_id": record.pk, "reason": code, **where})
    notify_admins(
        "To'lov xabari qayta ishlanmadi", f"Click buyurtma: {order_id or '-'}. Sabab: {code}.",
        type_="payment.dead_letter", data={"dead_letter_id": record.pk}, dedupe_key=f"payment-dlq:{code}",
    )


def _volidam_order_id(event: PaymentPaidEvent) -> uuid.UUID | None:
    """The order UUID we sent as ``external_service_id``. ``None`` for payments of the owner's other projects."""
    try:
        return uuid.UUID(event.order_account)
    except ValueError:
        return None


def apply_paid_event(event: PaymentPaidEvent) -> Outcome:
    from apps.orders.services import confirm_after_payment

    order_id = _volidam_order_id(event)
    if order_id is None:
        return Outcome.NOT_OURS
    payment_id = Payment.objects.filter(method=PaymentMethod.CLICK, order_id=order_id).values_list("pk", flat=True).first()
    if payment_id is None:
        raise PermanentError("ORDER_NOT_FOUND", f"No Click payment for order_account {event.order_account}")

    with transaction.atomic():
        # Same lock order as cancellation and cash collection: order first, then payment.
        order = Order.objects.select_for_update().get(payments__pk=payment_id)
        payment = Payment.objects.select_for_update().get(pk=payment_id)
        payment.order = order

        if event.amount_uzs != payment.amount:
            raise PermanentError("AMOUNT_MISMATCH", f"Expected {payment.amount}, received {event.amount_uzs}")
        _, first_time = ProcessedEvent.objects.get_or_create(consumer=CONSUMER, event_id=event.event_id)
        if not first_time:
            return Outcome.DUPLICATE
        if payment.status in (PaymentStatus.PAID, PaymentStatus.REFUND_PENDING, PaymentStatus.REFUNDED):
            # A new Click payment for an order that is already paid. Staff must return the extra money.
            raise PermanentError("PAID_TWICE", f"{order.order_number} was already paid by {payment.provider_order_id}")

        was_cancelled = payment.status == PaymentStatus.CANCELLED or order.is_final
        payment.paid_at = event.paid_at
        payment.provider_order_id = event.order_id
        data = {"order_id": event.order_id, "order_account": event.order_account, "amount_uzs": str(event.amount_uzs)}
        set_payment_status(payment, PaymentStatus.PAID, "click.paid", data=data, fields=["paid_at", "provider_order_id"])
        if was_cancelled:
            _money_for_closed_order(payment)
            return Outcome.REFUND_PENDING

        payload = payment_payload(payment)
        emit_event("payment.succeeded", aggregate_type="payment", aggregate_id=payment.id, payload=payload)
        realtime.send_on_commit(realtime.ADMIN_LIVE_GROUP, "payment.succeeded", payload)
        realtime.send_on_commit(realtime.order_group(order.id), "payment.succeeded", payload)
        confirm_after_payment(order)
        return Outcome.PAID


def _money_for_closed_order(payment: Payment) -> None:
    """The customer paid after the order was cancelled: the money must go back."""
    from apps.notifications.services import notify_admins

    set_payment_status(payment, PaymentStatus.REFUND_PENDING, "refund.requested", data={"reason": "paid after cancellation"})
    notify_admins(
        "Bekor qilingan buyurtma to'landi", f"{payment.order.order_number}: {payment.amount} so'm mijozga qaytarilishi kerak.",
        type_="payment.refund_needed", data={"order_id": str(payment.order_id), "payment_id": str(payment.pk)},
    )


def replay(record: DeadLetterEvent) -> Outcome:
    """Process a dead-lettered message again, e.g. after the cause was fixed."""
    try:
        event = parse(decode(record.envelope.get("raw", "")))
    except InvalidPaymentEvent as exc:
        raise PermanentError(exc.code, str(exc)) from exc
    with transaction.atomic():
        outcome = apply_paid_event(event)
        record.resolved_at = timezone.now()
        record.save(update_fields=["resolved_at"])
    return outcome
