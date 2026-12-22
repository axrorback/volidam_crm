from __future__ import annotations

from celery import shared_task
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.accounts.models import Role, User

from .models import Broadcast, Notification
from .services import deliver_push, enqueue_telegram


@shared_task(ignore_result=True, autoretry_for=(ConnectionError,), retry_backoff=True, max_retries=3)
def send_push_for_notification(notification_id: str) -> None:
    n = Notification.objects.filter(pk=notification_id).first()
    if n is None:
        return
    data = {"notification_id": str(n.id), "type": n.type, **{k: str(v) for k, v in n.data.items()}}
    deliver_push([n.user_id], n.title, n.body, data, notification_ids={n.user_id: n.id})


@shared_task(ignore_result=True)
def send_transient_push(user_id: str, title: str, body: str, data: dict) -> None:
    deliver_push([user_id], title, body, data)


def _audience_qs(b: Broadcast):
    qs = User.objects.filter(is_active=True)
    if b.audience == Broadcast.Audience.CUSTOMERS:
        return qs.filter(role=Role.CUSTOMER)
    if b.audience == Broadcast.Audience.COURIERS:
        return qs.filter(role=Role.COURIER, courier_profile__is_authorized=True)
    if b.audience == Broadcast.Audience.EVERYONE:
        return qs.filter(role__in=[Role.CUSTOMER, Role.COURIER])
    return qs.filter(pk__in=b.selected_users.values("pk"))


@shared_task(ignore_result=True)
def send_broadcast(broadcast_id: str) -> None:
    """Fan out a broadcast in chunks: persistent notification + FCM push."""
    with transaction.atomic():
        b = Broadcast.objects.select_for_update().filter(pk=broadcast_id).first()
        if b is None or b.status not in (Broadcast.Status.SCHEDULED, Broadcast.Status.DRAFT):
            return
        b.status = Broadcast.Status.SENDING
        b.started_at = timezone.now()
        b.recipient_count = _audience_qs(b).count()
        b.save(update_fields=["status", "started_at", "recipient_count", "updated_at"])

    data = {"type": "broadcast", "broadcast_id": str(b.id)}
    if b.deep_link:
        data["deep_link"] = b.deep_link
    image_url = b.image.url if b.image else None
    ids = list(_audience_qs(b).values_list("id", flat=True))
    try:
        for i in range(0, len(ids), 500):
            chunk = ids[i : i + 500]
            created = Notification.objects.bulk_create(
                [Notification(user_id=u, type="broadcast", title=b.title, body=b.message, data=data, broadcast=b) for u in chunk]
            )
            for n in created:
                enqueue_telegram(n.id)
            attempts, ok, failed = deliver_push(chunk, b.title, b.message, data, broadcast=b, image_url=image_url)
            Broadcast.objects.filter(pk=b.pk).update(
                attempt_count=F("attempt_count") + attempts, success_count=F("success_count") + ok, failure_count=F("failure_count") + failed
            )
        Broadcast.objects.filter(pk=b.pk).update(status=Broadcast.Status.SENT, finished_at=timezone.now())
    except Exception:
        Broadcast.objects.filter(pk=b.pk).update(status=Broadcast.Status.FAILED, finished_at=timezone.now())
        raise


@shared_task(ignore_result=True)
def send_due_broadcasts() -> int:
    due = list(Broadcast.objects.filter(status=Broadcast.Status.SCHEDULED, scheduled_at__lte=timezone.now()).values_list("id", flat=True))
    for bid in due:
        send_broadcast.delay(str(bid))
    return len(due)
