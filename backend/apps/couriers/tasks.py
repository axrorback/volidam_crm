from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.common.models import SystemSettings

from .models import CourierLocation, CourierProfile


@shared_task(ignore_result=True)
def purge_location_history() -> int:
    days = SystemSettings.load().location_retention_days
    deleted, _ = CourierLocation.objects.filter(received_at__lt=timezone.now() - timedelta(days=days)).delete()
    return deleted


@shared_task(ignore_result=True)
def check_inactive_couriers() -> int:
    """Alert admins when a courier with an active delivery stops sending location."""
    from apps.notifications.services import notify_admins
    from apps.orders.models import TRACKABLE_COURIER_STATUSES, Order

    s = SystemSettings.load()
    cutoff = timezone.now() - timedelta(minutes=s.courier_inactive_alert_minutes)
    busy = Order.objects.filter(status__in=TRACKABLE_COURIER_STATUSES).values_list("courier_id", flat=True)
    stale = CourierProfile.objects.filter(user_id__in=busy, inactive_alerted_at__isnull=True).filter(last_location_at__lt=cutoff).select_related("user")
    n = 0
    for p in stale:
        notify_admins(
            "Kuryer javob bermayapti",
            f"{p.user.full_name} {s.courier_inactive_alert_minutes} daqiqadan beri joylashuv yubormayapti (faol buyurtma bor).",
            type_="courier.inactive", data={"courier_id": str(p.user_id)},
        )
        CourierProfile.objects.filter(pk=p.pk).update(inactive_alerted_at=timezone.now())
        n += 1
    return n
