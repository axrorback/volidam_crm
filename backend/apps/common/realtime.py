"""Helpers for pushing events to WebSocket groups after a transaction commits."""

from __future__ import annotations

import json
import logging
from typing import Any

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction

logger = logging.getLogger(__name__)


def user_group(user_id) -> str:
    return f"user.{user_id}"


def courier_group(courier_user_id) -> str:
    return f"courier.{courier_user_id}"


def order_group(order_id) -> str:
    return f"order.{order_id}"


ADMIN_LIVE_GROUP = "admin.live"
SUPPORT_OPERATORS_GROUP = "support.operators"


def support_group(conversation_id) -> str:
    return f"support.{conversation_id}"


def _clean(payload: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(payload, cls=DjangoJSONEncoder))


def send_now(group: str, event_type: str, payload: dict[str, Any]) -> None:
    layer = get_channel_layer()
    if layer is None:
        return
    try:
        async_to_sync(layer.group_send)(group, {"type": "broadcast", "event": event_type, "payload": _clean(payload)})
    except Exception:  # pragma: no cover - realtime is best effort; REST is source of truth
        logger.warning("Realtime send failed", extra={"group": group, "event": event_type}, exc_info=True)


def send_on_commit(group: str, event_type: str, payload: dict[str, Any]) -> None:
    transaction.on_commit(lambda: send_now(group, event_type, payload))
