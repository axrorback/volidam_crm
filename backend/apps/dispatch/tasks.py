from datetime import timedelta

from celery import shared_task
from django.db.models import Q
from django.utils import timezone

from apps.orders.models import Order, OrderStatus

from .engine import run_dispatch
from .models import DispatchOffer
from .services import expire_offers


@shared_task(ignore_result=True)
def dispatch_order(order_id: str) -> int:
    return len(run_dispatch(order_id))


@shared_task(ignore_result=True)
def dispatch_sweep() -> dict:
    """Periodic safety net: expire offers and (re)dispatch idle READY orders."""
    expired = expire_offers()
    cutoff = timezone.now() - timedelta(seconds=15)
    idle = (
        Order.objects.filter(status=OrderStatus.READY_FOR_DISPATCH, courier__isnull=True)
        .filter(Q(last_dispatch_at__isnull=True) | Q(last_dispatch_at__lt=cutoff))
        .exclude(offer_links__offer__status=DispatchOffer.Status.PENDING)
        .values_list("id", flat=True)[:200]
    )
    created = sum(len(run_dispatch(oid)) for oid in idle)
    return {"expired": expired, "offers": created}
