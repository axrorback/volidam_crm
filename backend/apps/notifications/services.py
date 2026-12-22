from __future__ import annotations

import logging

from django.core.cache import cache
from django.db import transaction

from apps.accounts.models import Role, User
from apps.common import realtime

from .models import Device, Notification, PushLog
from .push import PushMessage, get_push_provider

logger = logging.getLogger(__name__)


def deliver_push(user_ids: list, title: str, body: str, data: dict, *, notification_ids: dict | None = None, broadcast=None, image_url: str | None = None) -> tuple[int, int, int]:
    """Send a push to every active device of ``user_ids``. Returns (attempts, ok, failed).
    Invalid tokens are deactivated."""
    devices = list(Device.objects.filter(user_id__in=user_ids, is_active=True))
    if not devices:
        return 0, 0, 0
    messages = [PushMessage(d.fcm_token, title, body, data, image_url) for d in devices]
    results = get_push_provider().send_many(messages)
    by_token = {d.fcm_token: d for d in devices}
    logs, invalid, ok = [], [], 0
    for r in results:
        dev = by_token.get(r.token)
        ok += int(r.success)
        if r.invalid_token and dev:
            invalid.append(dev.id)
        logs.append(PushLog(
            device=dev, notification_id=(notification_ids or {}).get(dev.user_id) if dev else None, broadcast=broadcast,
            success=r.success, error=r.error[:255], provider_message_id=r.message_id[:255],
        ))
    PushLog.objects.bulk_create(logs)
    if invalid:
        Device.objects.filter(id__in=invalid).update(is_active=False)
    return len(results), ok, len(results) - ok


def _ws_payload(n: Notification) -> dict:
    return {"id": str(n.id), "type": n.type, "title": n.title, "body": n.body, "data": n.data, "created_at": n.created_at.isoformat()}


def enqueue_telegram(notification_id) -> None:
    def enqueue():
        from apps.telegram_accounts.tasks import send_telegram_notification

        try:
            send_telegram_notification.delay(str(notification_id))
        except Exception:
            logger.warning("Telegram enqueue failed", extra={"notification_id": str(notification_id)}, exc_info=True)

    transaction.on_commit(enqueue)


def notify_user(user_id, title: str, body: str, *, type_: str, data: dict | None = None, push: bool = True) -> Notification:
    """Persist an in-app notification, then deliver it over WebSocket, Telegram and FCM (async)."""
    n = Notification.objects.create(user_id=user_id, type=type_, title=title, body=body, data=data or {})
    realtime.send_on_commit(realtime.user_group(user_id), "notification.new", _ws_payload(n))
    enqueue_telegram(n.id)
    if push:
        def enqueue():
            from .tasks import send_push_for_notification

            try:
                send_push_for_notification.delay(str(n.id))
            except Exception:
                logger.warning("Push enqueue failed", exc_info=True)

        transaction.on_commit(enqueue)
    return n


def push_only(user_id, title: str, body: str, data: dict) -> None:
    """Transient push (e.g. delivery offers) without a persistent notification."""
    def enqueue():
        from .tasks import send_transient_push

        try:
            send_transient_push.delay(str(user_id), title, body, {k: str(v) for k, v in data.items()})
        except Exception:
            logger.warning("Push enqueue failed", exc_info=True)

    transaction.on_commit(enqueue)


def notify_admins(title: str, body: str, *, type_: str, data: dict | None = None, dedupe_key: str | None = None, dedupe_seconds: int = 600) -> int:
    if dedupe_key and not cache.add(f"admin-alert:{dedupe_key}", 1, dedupe_seconds):
        return 0
    admins = list(User.objects.filter(role__in=Role.admin_roles(), is_active=True).values_list("id", flat=True))
    Notification.objects.bulk_create([Notification(user_id=a, type=type_, title=title, body=body, data=data or {}) for a in admins])
    realtime.send_on_commit(realtime.ADMIN_LIVE_GROUP, "admin.alert", {"type": type_, "title": title, "body": body, "data": data or {}})
    return len(admins)
