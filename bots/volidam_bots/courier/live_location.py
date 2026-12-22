"""Keeps the backend's courier location fresh from a Telegram live location.

Telegram sends an update only when the phone moves, but dispatch ignores
couriers whose position is older than a few minutes. So the last point of an
active live location is repeated for a while.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Protocol

from aiogram.types import Location

from ..core.api import ApiError, VolidamApi

logger = logging.getLogger(__name__)
REPEAT_EVERY = 60
MAX_SILENCE = 30 * 60  # stop repeating: the phone is probably off
IGNORED = {"LOCATION_RATE_LIMITED", "RATE_LIMITED", "LOCATION_LOW_ACCURACY"}
STOP = {"COURIER_OFFLINE", "COURIER_NOT_AUTHORIZED", "FORBIDDEN", "TELEGRAM_NOT_LINKED", "ACCOUNT_SUSPENDED"}


class HashStore(Protocol):
    async def hset(self, name: str, key: str, value: str): ...
    async def hdel(self, name: str, *keys: str): ...
    async def hgetall(self, name: str) -> dict: ...


class LiveLocations:
    KEY = "courier-bot:live-locations"

    def __init__(self, api: VolidamApi, store: HashStore, now=time.time):
        self.api, self.store, self.now = api, store, now

    async def update(self, telegram_id: int, location: Location, live_until: float | None) -> None:
        """Report a new point. ``live_until`` is None for a single, non-live location."""
        point = {"latitude": location.latitude, "longitude": location.longitude, "accuracy": location.horizontal_accuracy}
        if live_until is not None and live_until > self.now():
            until = min(live_until, self.now() + MAX_SILENCE)
            await self.store.hset(self.KEY, str(telegram_id), json.dumps({"point": point, "until": until}))
        else:
            await self.forget(telegram_id)
        await self._report(telegram_id, point)

    async def forget(self, telegram_id: int) -> None:
        await self.store.hdel(self.KEY, str(telegram_id))

    async def _report(self, telegram_id: int, point: dict) -> None:
        try:
            await self.api.for_user(telegram_id).post("/courier/location/", point)
        except ApiError as exc:
            if exc.code not in IGNORED:
                raise

    async def repeat_once(self) -> None:
        for raw_id, raw in (await self.store.hgetall(self.KEY)).items():
            telegram_id, entry = int(raw_id), json.loads(raw)
            if entry["until"] <= self.now():
                await self.forget(telegram_id)
                continue
            try:
                await self._report(telegram_id, entry["point"])
            except ApiError as exc:
                if exc.code in STOP:
                    await self.forget(telegram_id)

    async def run(self) -> None:
        while True:
            await asyncio.sleep(REPEAT_EVERY)
            try:
                await self.repeat_once()
            except Exception:
                logger.exception("Live location refresh failed")
