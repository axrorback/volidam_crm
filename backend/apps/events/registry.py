"""Event handler registry shared by the Kafka consumer and the local relay."""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable

from django.db import IntegrityError, transaction

from .models import DeadLetterEvent, ProcessedEvent

logger = logging.getLogger(__name__)

Handler = Callable[[dict], None]
_handlers: dict[str, dict[str, list[Handler]]] = defaultdict(lambda: defaultdict(list))


def handles(*event_types: str, consumer: str):
    def decorator(fn: Handler) -> Handler:
        for et in event_types:
            _handlers[consumer][et].append(fn)
        return fn

    return decorator


def consumers() -> list[str]:
    return list(_handlers.keys())


def handle_envelope(consumer: str, envelope: dict) -> bool:
    """Run handlers for one event exactly once per consumer. Returns True if processed now."""
    handlers = _handlers.get(consumer, {}).get(envelope.get("event_type", ""), [])
    if not handlers:
        return False
    try:
        with transaction.atomic():
            ProcessedEvent.objects.create(consumer=consumer, event_id=envelope["event_id"])
            for handler in handlers:
                handler(envelope)
    except IntegrityError:
        logger.info("Duplicate event skipped", extra={"event_id": envelope.get("event_id"), "consumer": consumer})
        return False
    return True


def dead_letter(consumer: str, envelope: dict, error: str) -> DeadLetterEvent:
    return DeadLetterEvent.objects.create(
        consumer=consumer, event_id=envelope.get("event_id"), event_type=envelope.get("event_type", ""),
        envelope=envelope, error=error[:5000],
    )
