"""Outbox relay: publishes committed outbox rows to Kafka (or, when Kafka is
disabled, dispatches them to the local handler registry)."""

from __future__ import annotations

import json
import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import OutboxEvent
from .registry import consumers, dead_letter, handle_envelope

logger = logging.getLogger(__name__)


def _publish_kafka(events: list[OutboxEvent]) -> dict:
    from integrations.kafka.config import get_producer

    producer = get_producer()
    errors: dict = {}

    for ev in events:
        def cb(err, msg, ev_id=ev.id):
            if err is not None:
                errors[ev_id] = str(err)

        producer.produce(
            ev.topic, key=ev.aggregate_id.encode(), value=json.dumps(ev.envelope()).encode(),
            headers={"event_type": ev.event_type, "schema_version": str(ev.schema_version)}, on_delivery=cb,
        )
    remaining = producer.flush(10)
    if remaining:
        for ev in events:
            errors.setdefault(ev.id, "flush timeout")
    return errors


def _dispatch_local(events: list[OutboxEvent]) -> dict:
    errors: dict = {}
    for ev in events:
        env = ev.envelope()
        for consumer in consumers():
            try:
                handle_envelope(consumer, env)
            except Exception as exc:  # handler failure -> retry the event later
                logger.exception("Local handler failed", extra={"event_id": str(ev.id), "consumer": consumer})
                errors[ev.id] = f"{consumer}: {exc}"
    return errors


def publish_pending(limit: int | None = None) -> int:
    limit = limit or settings.OUTBOX_BATCH_SIZE
    now = timezone.now()
    with transaction.atomic():
        events = list(
            OutboxEvent.objects.select_for_update(skip_locked=True)
            .filter(status__in=[OutboxEvent.Status.PENDING, OutboxEvent.Status.FAILED])
            .exclude(next_attempt_at__gt=now)
            .order_by("created_at")[:limit]
        )
        if not events:
            return 0
        errors = _publish_kafka(events) if settings.KAFKA_ENABLED else _dispatch_local(events)
        for ev in events:
            if ev.id in errors:
                ev.retry_count += 1
                ev.last_error = errors[ev.id][:2000]
                if ev.retry_count >= settings.OUTBOX_MAX_RETRIES:
                    ev.status = OutboxEvent.Status.DEAD
                    dead_letter("outbox-relay", ev.envelope(), ev.last_error)
                else:
                    ev.status = OutboxEvent.Status.FAILED
                    ev.next_attempt_at = now + timedelta(seconds=min(300, 2 ** ev.retry_count))
            else:
                ev.status = OutboxEvent.Status.PUBLISHED
                ev.published_at = now
            ev.save(update_fields=["status", "retry_count", "last_error", "published_at", "next_attempt_at"])
    return len(events)
