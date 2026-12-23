"""Delivery completion: cash taken, the courier's note and, when the settings ask for them, a photo and GPS evidence.

GPS is treated as evidence with a confidence level, never as absolute proof.
"""

from __future__ import annotations

import hashlib
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.common import realtime
from apps.common.exceptions import Conflict, NotFound, ServiceError
from apps.common.geo import haversine_m, make_point
from apps.common.models import SystemSettings
from apps.couriers.models import CourierProfile
from apps.events.outbox import emit_event
from apps.notifications.services import notify_user
from apps.orders.models import DeliveryReview, Order, OrderStatus, PaymentStatus
from apps.orders.services import transition
from apps.payments.balance import record_order_cash
from apps.payments.services import active_payment, confirm_cash_collection

from .models import DeliveryProof, ReviewStatus, VerificationResult

S = OrderStatus


def classify(distance_m: float, accuracy: float | None, s: SystemSettings) -> str:
    """Classify a delivery location against configured thresholds.

    The GPS accuracy radius is subtracted from the distance so that a poor
    fix does not automatically turn a legitimate delivery into a mismatch.
    """
    acc = accuracy or 0.0
    effective = max(0.0, distance_m - acc)
    if effective <= s.delivery_normal_threshold_m:
        return VerificationResult.VERIFIED
    if acc > s.delivery_poor_accuracy_m and effective <= s.delivery_warning_threshold_m:
        return VerificationResult.LOW_ACCURACY
    if effective <= s.delivery_warning_threshold_m:
        return VerificationResult.WARNING
    return VerificationResult.CRITICAL


def _sha256(file) -> str:
    h = hashlib.sha256()
    for chunk in file.chunks():
        h.update(chunk)
    file.seek(0)
    return h.hexdigest()


def _finish_delivery(order: Order, actor, comment: str) -> None:
    transition(order, S.DELIVERED, actor, comment)
    record_order_cash(active_payment(order))
    seconds = int((order.delivered_at - (order.accepted_at or order.created_at)).total_seconds())
    CourierProfile.objects.filter(user_id=order.courier_id).update(
        total_delivered=F("total_delivered") + 1, total_delivery_seconds=F("total_delivery_seconds") + max(seconds, 0)
    )
    emit_event(
        "delivery.completed", aggregate_type="order", aggregate_id=order.id,
        payload={"order_id": str(order.id), "order_number": order.order_number, "courier_id": str(order.courier_id), "customer_id": str(order.customer_id), "duration_seconds": seconds},
    )


def complete_delivery(order_id, courier, *, cash_amount: Decimal | None = None, latitude: float | None = None, longitude: float | None = None,
                      accuracy: float | None = None, captured_at=None, photo=None, note: str = "", capture_source: str = "camera",
                      device_info: dict | None = None) -> DeliveryProof:
    s = SystemSettings.load()
    now = timezone.now()
    if photo is None and s.delivery_photo_required:
        raise ServiceError("A photo is required to complete the delivery.", "PHOTO_REQUIRED")
    # The courier bot accepts only photos sent straight to the chat, never forwarded ones.
    if capture_source not in ("camera", "telegram"):
        raise ServiceError("Delivery proof must be captured with the in-app camera.", "CAMERA_REQUIRED")
    captured_at = captured_at or now
    if timezone.is_naive(captured_at):
        captured_at = timezone.make_aware(captured_at)
    if captured_at > now + timedelta(seconds=60) or captured_at < now - timedelta(seconds=s.delivery_photo_max_age_seconds):
        raise ServiceError("The photo must be taken just now.", "PHOTO_STALE")
    point = None
    if s.delivery_location_required:
        if latitude is None or longitude is None:
            raise ServiceError("The courier's location is required to complete the delivery.", "LOCATION_REQUIRED")
        try:
            point = make_point(latitude, longitude)
        except ValueError as exc:
            raise ServiceError("Invalid GPS coordinates.", "INVALID_LOCATION") from exc
    digest = _sha256(photo) if photo else ""

    with transaction.atomic():
        if cash_amount is not None:
            confirm_cash_collection(order_id, courier, cash_amount)
        order = Order.objects.select_for_update().filter(pk=order_id, courier=courier).first()
        if order is None:
            raise NotFound("Order not found.")
        if order.status != S.ON_THE_WAY:
            raise Conflict("Start the delivery before completing it.", "INVALID_ORDER_STATE")
        if order.delivery_review == DeliveryReview.PENDING:
            raise Conflict("Delivery proof is already awaiting admin review.", "REVIEW_PENDING")
        if order.payment_status != PaymentStatus.PAID:
            code = "CASH_NOT_CONFIRMED" if order.payment_method == "CASH" else "PAYMENT_NOT_CONFIRMED"
            raise Conflict("Payment must be confirmed before completing the delivery.", code)
        if digest and DeliveryProof.objects.filter(photo_sha256=digest).exists():
            raise ServiceError("This photo was already used as delivery proof.", "DUPLICATE_PHOTO")

        distance, result = None, VerificationResult.NOT_CHECKED
        if point:
            dest = order.delivery_location
            distance = round(haversine_m(latitude, longitude, dest.y, dest.x), 1)
            result = classify(distance, accuracy, s)
        needs_review = result == VerificationResult.CRITICAL and s.delivery_critical_requires_review
        proof = DeliveryProof(
            order=order, courier=courier, captured_location=point, gps_accuracy=accuracy if point else None, captured_at=captured_at,
            distance_m=distance, result=result, courier_note=note.strip()[:500], capture_source=capture_source,
            device_info=device_info or {}, photo_sha256=digest,
            review_status=ReviewStatus.PENDING if needs_review else ReviewStatus.NOT_REQUIRED,
        )
        if photo:
            proof.photo.save(f"{order.order_number}.jpg", photo, save=False)
        proof.save()

        if result not in (VerificationResult.VERIFIED, VerificationResult.NOT_CHECKED):
            order.is_flagged = True
            payload = {
                "order_id": str(order.id), "order_number": order.order_number, "proof_id": str(proof.id),
                "courier_id": str(courier.pk), "distance_m": proof.distance_m, "accuracy": accuracy, "result": result,
            }
            emit_event("delivery.location_mismatch", aggregate_type="order", aggregate_id=order.id, payload=payload)
            realtime.send_on_commit(realtime.ADMIN_LIVE_GROUP, "delivery.discrepancy", payload)
            from apps.audit.services import audit

            audit(courier, "delivery.location_mismatch", order, metadata=payload)

        if needs_review:
            order.delivery_review = DeliveryReview.PENDING
            order.save(update_fields=["is_flagged", "delivery_review", "updated_at"])
        else:
            order.save(update_fields=["is_flagged", "updated_at"])
            _finish_delivery(order, courier, f"Delivered ({result}, {distance} m)" if point else "Delivered")
    return proof


def review_proof(proof_id, admin, approve: bool, comment: str = "") -> DeliveryProof:
    with transaction.atomic():
        proof = DeliveryProof.objects.select_for_update().filter(pk=proof_id).first()
        if proof is None:
            raise NotFound("Delivery proof not found.")
        if proof.review_status != ReviewStatus.PENDING:
            raise Conflict("This proof is not awaiting review.", "NOT_PENDING_REVIEW")
        order = Order.objects.select_for_update().get(pk=proof.order_id)
        data = {"order_id": str(order.id)}
        proof.review_status = ReviewStatus.APPROVED if approve else ReviewStatus.REJECTED
        proof.reviewed_by = admin
        proof.reviewed_at = timezone.now()
        proof.review_comment = comment[:500]
        proof.save(update_fields=["review_status", "reviewed_by", "reviewed_at", "review_comment", "updated_at"])
        order.delivery_review = DeliveryReview.APPROVED if approve else DeliveryReview.REJECTED
        order.save(update_fields=["delivery_review", "updated_at"])
        if approve:
            _finish_delivery(order, admin, f"Delivery approved after review. {comment}".strip())
            notify_user(order.courier_id, "Yetkazish tasdiqlandi", f"{order.order_number} qabul qilindi.", type_="courier.proof_approved", data=data)
        else:
            # Courier must provide new evidence (or report a failed delivery).
            order.delivery_review = DeliveryReview.NONE
            order.save(update_fields=["delivery_review", "updated_at"])
            realtime.send_on_commit(realtime.courier_group(order.courier_id), "delivery.proof_rejected", {**data, "comment": comment})
            reason = f" Izoh: {comment}" if comment else ""
            notify_user(
                order.courier_id, "Yetkazish tasdiqlanmadi", f"{order.order_number} bo'yicha rasm va joylashuvni qayta yuboring.{reason}",
                type_="courier.proof_rejected", data=data,
            )
        from apps.audit.services import audit

        audit(admin, "delivery.proof_reviewed", proof, metadata={"approved": approve, "comment": comment})
    return proof


FAILURE_REASONS = {
    "CUSTOMER_NOT_FOUND": "Mijoz topilmadi",
    "CUSTOMER_NO_ANSWER": "Mijoz javob bermadi",
    "CUSTOMER_REFUSED": "Mijoz rad etdi",
    "ADDRESS_INCORRECT": "Manzil noto'g'ri",
    "OTHER": "Boshqa sabab",
}


def report_failure(order_id, courier, reason: str, note: str = "") -> Order:
    if reason not in FAILURE_REASONS:
        raise ServiceError("Unknown failure reason.", "INVALID_REASON")
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(pk=order_id, courier=courier).first()
        if order is None:
            raise NotFound("Order not found.")
        order.failure_reason = reason
        transition(order, S.FAILED_DELIVERY, courier, f"{FAILURE_REASONS[reason]}. {note}".strip(), extra_fields=["failure_reason"])
        CourierProfile.objects.filter(user=courier).update(total_failed=F("total_failed") + 1)
        emit_event("order.failed_delivery", aggregate_type="order", aggregate_id=order.id,
                   payload={"order_id": str(order.id), "order_number": order.order_number, "reason": FAILURE_REASONS[reason], "courier_id": str(courier.pk)})
    return order


def confirm_pickup(order_id, courier) -> Order:
    from apps.inventory.services import issue_for_order

    with transaction.atomic():
        order = Order.objects.select_for_update().filter(pk=order_id, courier=courier).first()
        if order is None:
            raise NotFound("Order not found.")
        transition(order, S.PICKED_UP, courier, "Picked up from warehouse")
        issue_for_order(order, actor=courier)
    return order


def start_delivery(order_id, courier) -> Order:
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(pk=order_id, courier=courier).first()
        if order is None:
            raise NotFound("Order not found.")
        return transition(order, S.ON_THE_WAY, courier, "On the way to customer")
