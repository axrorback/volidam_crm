from __future__ import annotations

import json
from typing import Any

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder

from .models import OutboxEvent

# event type prefix -> topic suffix
TOPIC_BY_PREFIX = {
    "order": "orders",
    "payment": "payments",
    "courier": "deliveries",
    "delivery": "deliveries",
    "notification": "notifications",
    "inventory": "inventory",
    "audit": "audit",
    "support": "support",
}
SCHEMA_VERSION = 1


def topic_for(event_type: str) -> str:
    prefix = event_type.split(".", 1)[0]
    return f"{settings.KAFKA_TOPIC_PREFIX}.{TOPIC_BY_PREFIX.get(prefix, 'misc')}"


def emit_event(event_type: str, *, aggregate_type: str, aggregate_id, payload: dict[str, Any]) -> OutboxEvent:
    """Record a domain event in the outbox. Call inside the business transaction."""
    clean = json.loads(json.dumps(payload, cls=DjangoJSONEncoder))
    return OutboxEvent.objects.create(
        event_type=event_type,
        topic=topic_for(event_type),
        aggregate_type=aggregate_type,
        aggregate_id=str(aggregate_id),
        schema_version=SCHEMA_VERSION,
        payload=clean,
    )
