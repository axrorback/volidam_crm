"""WebSocket consumers. REST stays the source of truth; sockets push deltas.

Message envelope (server -> client): ``{"type": "<event>", "payload": {...}}``
Heartbeat: client sends ``{"type": "ping"}``, server replies ``{"type": "pong"}``.
"""

from __future__ import annotations

import json
import time

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.core.serializers.json import DjangoJSONEncoder

from apps.accounts.models import Role
from apps.common import realtime

CLOSE_UNAUTHORIZED = 4401
CLOSE_FORBIDDEN = 4403
CLOSE_RATE_LIMIT = 4429


class BaseConsumer(AsyncJsonWebsocketConsumer):
    allowed_roles: tuple[str, ...] = ()
    rate_per_10s = 30

    @classmethod
    async def encode_json(cls, content):
        return json.dumps(content, cls=DjangoJSONEncoder)

    async def connect(self):
        user = self.scope.get("user")
        if user is None or not user.is_authenticated:
            await self.close(code=CLOSE_UNAUTHORIZED)
            return
        if self.allowed_roles and user.role not in self.allowed_roles:
            await self.close(code=CLOSE_FORBIDDEN)
            return
        if not await self.authorize(user):
            await self.close(code=CLOSE_FORBIDDEN)
            return
        self.groups_joined: list[str] = []
        self._window = (time.monotonic(), 0)
        for group in await self.get_groups(user):
            await self.channel_layer.group_add(group, self.channel_name)
            self.groups_joined.append(group)
        subprotocols = self.scope.get("subprotocols") or []
        await self.accept(subprotocol=next((p for p in subprotocols if p.startswith("bearer.")), None))
        await self.on_connected(user)

    async def disconnect(self, code):
        for group in getattr(self, "groups_joined", []):
            await self.channel_layer.group_discard(group, self.channel_name)

    async def authorize(self, user) -> bool:
        return True

    async def get_groups(self, user) -> list[str]:
        return []

    async def on_connected(self, user) -> None:
        pass

    def _rate_ok(self) -> bool:
        start, count = self._window
        now = time.monotonic()
        if now - start > 10:
            self._window = (now, 1)
            return True
        self._window = (start, count + 1)
        return count + 1 <= self.rate_per_10s

    async def receive_json(self, content, **kwargs):
        if not self._rate_ok():
            await self.send_json({"type": "error", "payload": {"code": "RATE_LIMITED"}})
            await self.close(code=CLOSE_RATE_LIMIT)
            return
        if not isinstance(content, dict):
            return
        if content.get("type") == "ping":
            await self.send_json({"type": "pong", "payload": {"ts": time.time()}})
            return
        await self.handle(content)

    async def handle(self, content: dict) -> None:
        await self.send_json({"type": "error", "payload": {"code": "UNSUPPORTED", "message": "Unsupported message type"}})

    async def broadcast(self, event):
        await self.send_json({"type": event["event"], "payload": event["payload"]})


class NotificationConsumer(BaseConsumer):
    """/ws/notifications/ - per-user notification stream (all roles)."""

    async def get_groups(self, user):
        return [realtime.user_group(user.pk)]


class CourierConsumer(BaseConsumer):
    """/ws/courier/ and /ws/courier/location/ - offers, order updates, location ingest."""

    allowed_roles = (Role.COURIER,)
    rate_per_10s = 20

    async def authorize(self, user):
        profile = getattr(user, "courier_profile", None)
        return bool(profile and profile.is_authorized)

    async def get_groups(self, user):
        return [realtime.courier_group(user.pk), realtime.user_group(user.pk)]

    async def on_connected(self, user):
        offers = await self._pending_offers(user)
        await self.send_json({"type": "offers.snapshot", "payload": {"offers": offers}})

    @database_sync_to_async
    def _pending_offers(self, user):
        from django.utils import timezone

        from apps.dispatch.models import DispatchOffer
        from apps.dispatch.services import offer_payload

        return [offer_payload(o) for o in DispatchOffer.objects.filter(courier=user, status="PENDING", expires_at__gt=timezone.now())]

    async def handle(self, content):
        if content.get("type") == "location.update":
            result = await self._record(content)
            await self.send_json(result)
            return
        await super().handle(content)

    @database_sync_to_async
    def _record(self, content):
        from django.utils.dateparse import parse_datetime

        from apps.common.exceptions import ServiceError
        from apps.couriers.services import record_location

        try:
            ts = parse_datetime(content["timestamp"]) if content.get("timestamp") else None
            data = record_location(
                self.scope["user"], latitude=float(content["latitude"]), longitude=float(content["longitude"]),
                accuracy=float(content["accuracy"]) if content.get("accuracy") is not None else None,
                speed=float(content["speed"]) if content.get("speed") is not None else None,
                heading=float(content["heading"]) if content.get("heading") is not None else None,
                timestamp=ts,
            )
            return {"type": "location.ack", "payload": {"recorded_at": data["recorded_at"]}}
        except (KeyError, TypeError, ValueError):
            return {"type": "error", "payload": {"code": "INVALID_LOCATION"}}
        except ServiceError as exc:
            return {"type": "error", "payload": {"code": exc.code, "message": exc.message}}


class OrderTrackingConsumer(BaseConsumer):
    """/ws/orders/<order_id>/tracking/ - order owner or staff only."""

    async def authorize(self, user):
        self.order_id = self.scope["url_route"]["kwargs"]["order_id"]
        return await self._can_view(user)

    @database_sync_to_async
    def _can_view(self, user):
        from apps.orders.models import Order

        if user.role in Role.staff_roles():
            return Order.objects.filter(pk=self.order_id).exists()
        return Order.objects.filter(pk=self.order_id, customer=user).exists()

    async def get_groups(self, user):
        return [realtime.order_group(self.order_id)]

    async def on_connected(self, user):
        await self.send_json({"type": "tracking.snapshot", "payload": await self._snapshot()})

    @database_sync_to_async
    def _snapshot(self):
        from apps.orders.selectors import order_detail_qs, tracking_payload

        return tracking_payload(order_detail_qs().get(pk=self.order_id))

    async def handle(self, content):
        if content.get("type") == "sync":
            await self.on_connected(self.scope["user"])
            return
        await super().handle(content)


class AdminLiveConsumer(BaseConsumer):
    """/ws/admin/live/ - courier locations, new orders, payments, alerts."""

    allowed_roles = (Role.ADMIN, Role.SUPERADMIN)

    async def get_groups(self, user):
        return [realtime.ADMIN_LIVE_GROUP, realtime.user_group(user.pk)]

    async def on_connected(self, user):
        await self.send_json({"type": "live.snapshot", "payload": await self._snapshot()})

    @database_sync_to_async
    def _snapshot(self):
        from apps.adminpanel.selectors import live_map_snapshot

        return live_map_snapshot()


class SupportConversationConsumer(BaseConsumer):
    """/ws/support/<conversation_id>/ - requester or staff."""

    async def authorize(self, user):
        self.conversation_id = self.scope["url_route"]["kwargs"]["conversation_id"]
        return await self._allowed(user)

    @database_sync_to_async
    def _allowed(self, user):
        from apps.support.models import Conversation

        qs = Conversation.objects.filter(pk=self.conversation_id)
        if user.role not in Role.staff_roles():
            qs = qs.filter(requester=user)
        return qs.exists()

    async def get_groups(self, user):
        return [realtime.support_group(self.conversation_id)]

    async def handle(self, content):
        kind = content.get("type")
        user = self.scope["user"]
        if kind == "message.send":
            result = await self._send(content)
            await self.send_json(result)
        elif kind == "typing":
            await self.channel_layer.group_send(
                realtime.support_group(self.conversation_id),
                {"type": "broadcast", "event": "support.typing", "payload": {"user_id": str(user.pk), "role": user.role, "name": user.full_name}},
            )
        elif kind == "read":
            await self._read()
        else:
            await super().handle(content)

    @database_sync_to_async
    def _send(self, content):
        from apps.common.exceptions import ServiceError
        from apps.support import services

        try:
            conv = services.get_conversation_for(self.scope["user"], self.conversation_id)
            msg = services.post_message(conv, self.scope["user"], body=str(content.get("body", ""))[:4000], client_id=str(content.get("client_id", ""))[:64])
            return {"type": "message.ack", "payload": services.message_payload(msg)}
        except ServiceError as exc:
            return {"type": "error", "payload": {"code": exc.code, "message": exc.message}}

    @database_sync_to_async
    def _read(self):
        from apps.support import services

        services.mark_read(services.get_conversation_for(self.scope["user"], self.conversation_id), self.scope["user"])


class SupportOperatorConsumer(BaseConsumer):
    """/ws/support/operator/ - live queue for operators."""

    allowed_roles = Role.staff_roles()

    async def get_groups(self, user):
        return [realtime.SUPPORT_OPERATORS_GROUP, realtime.user_group(user.pk)]
