from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.common.models import SystemSettings

from .models import Order, OrderStatus


@shared_task(ignore_result=True)
def expire_unpaid_orders() -> int:
    """Cancel Click orders whose payment never completed and release their stock."""

    ttl = SystemSettings.load().unpaid_order_ttl_minutes
    cutoff = timezone.now() - timedelta(minutes=ttl)
    count = 0
    for order in Order.objects.filter(status=OrderStatus.PENDING_PAYMENT, created_at__lt=cutoff).select_related("customer")[:200]:
        try:
            _system_cancel(order)
            count += 1
        except Exception:  # state changed concurrently (e.g. payment just completed)
            continue
    return count


def _system_cancel(order):
    from django.db import transaction

    from apps.inventory.services import release_for_order
    from apps.payments.services import handle_order_cancellation

    from .services import lock_order, transition

    with transaction.atomic():
        order = lock_order(order.pk)
        if order.status != OrderStatus.PENDING_PAYMENT:
            return
        order.cancel_reason = "Payment timeout"
        transition(order, OrderStatus.CANCELLED, None, "Payment not completed in time", extra_fields=["cancel_reason"])
        release_for_order(order)
        handle_order_cancellation(order)
