"""Drives the real dispatchers with fake Telegram and backend ends."""

from __future__ import annotations

import itertools
import json
from datetime import UTC, datetime

import httpx
import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import AnswerCallbackQuery, DeleteMessage, GetFile
from aiogram.types import File, Message, Update

from volidam_bots.core.api import VolidamApi
from volidam_bots.core.runtime import build_bot, build_dispatcher
from volidam_bots.courier.handlers import courier_routers
from volidam_bots.courier.live_location import LiveLocations
from volidam_bots.customer.handlers import customer_routers

APP_URL = "https://app.example.uz"
USER = {"id": 501, "is_bot": False, "first_name": "Ali", "last_name": "Valiyev", "username": "ali"}
CHAT = {"id": 501, "type": "private"}


class FakeTelegram(BaseSession):
    """Records every Bot API call and answers like Telegram would."""

    def __init__(self):
        super().__init__()
        self.calls = []

    async def make_request(self, bot: Bot, method, timeout=None):
        self.calls.append(method)
        if isinstance(method, (AnswerCallbackQuery, DeleteMessage)):
            return True
        if isinstance(method, GetFile):
            return File(file_id="f", file_unique_id="u", file_path="photos/1.jpg")
        return Message(message_id=len(self.calls), date=datetime.now(UTC), chat=CHAT, text=getattr(method, "text", None) or "x").as_(bot)

    async def stream_content(self, url, headers=None, timeout=30, chunk_size=65536, raise_for_status=True):
        yield b"jpeg-bytes"

    async def close(self):
        pass


class FakeBackend:
    """Answers from ``routes``; a value may be data, an (status, code, details) error or a list of those."""

    def __init__(self):
        self.routes, self.requests = {}, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/api/v1")
        self.requests.append((request.method, path, request))
        answer = self.routes.get((request.method, path))
        if isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if answer is None:
            return httpx.Response(404, json={"success": False, "error": {"code": "NOT_FOUND"}})
        if isinstance(answer, tuple):
            status, code, *details = answer
            return httpx.Response(status, json={"success": False, "error": {"code": code, "details": details[0] if details else None}})
        return httpx.Response(200, json={"success": True, "data": answer})

    def body(self, method: str, path: str) -> dict:
        return json.loads(next(r for m, p, r in reversed(self.requests) if (m, p) == (method, path)).content)

    def called(self, method: str, path: str) -> int:
        return sum((m, p) == (method, path) for m, p, _ in self.requests)


class DictStore:
    def __init__(self):
        self.data = {}

    async def hset(self, name, key, value):
        self.data[key] = value

    async def hdel(self, name, *keys):
        for k in keys:
            self.data.pop(k, None)

    async def hgetall(self, name):
        return dict(self.data)


class Chat:
    """One person's conversation with a bot."""

    ids = itertools.count(1)

    def __init__(self, dispatcher, bot, telegram, backend):
        self.dp, self.bot, self.telegram, self.backend = dispatcher, bot, telegram, backend

    async def _feed(self, **update):
        before = len(self.telegram.calls)
        await self.dp.feed_update(self.bot, Update.model_validate({"update_id": next(self.ids), **update}, context={"bot": self.bot}))
        return self.telegram.calls[before:]

    def _message(self, **fields):
        return {"message_id": next(self.ids), "date": int(datetime.now(UTC).timestamp()), "chat": CHAT, "from": USER, **fields}

    async def say(self, text: str):
        return await self._feed(message=self._message(text=text))

    async def send(self, **fields):
        return await self._feed(message=self._message(**fields))

    async def edit(self, **fields):
        return await self._feed(edited_message=self._message(edit_date=1, **fields))

    async def tap(self, data: str, old: bool = False):
        message = {"message_id": 5, "date": 0, "chat": CHAT} if old else self._message(text="old")
        return await self._feed(callback_query={"id": "1", "from": USER, "chat_instance": "1", "data": data, "message": message})


def texts(calls) -> str:
    return "\n".join(c.text for c in calls if getattr(c, "text", None))


def buttons(calls) -> list:
    """Every inline and reply button in the calls."""
    found = []
    for c in calls:
        markup = getattr(c, "reply_markup", None)
        for row in getattr(markup, "inline_keyboard", None) or getattr(markup, "keyboard", None) or []:
            found += row
    return found


@pytest.fixture
def backend():
    return FakeBackend()


def _chat(backend, routers, **context) -> Chat:
    telegram = FakeTelegram()
    api = VolidamApi("http://backend/api/v1", "secret", httpx.MockTransport(backend))
    context = {k: v(api) for k, v in context.items()}
    return Chat(build_dispatcher(api, MemoryStorage(), *routers, **context), build_bot("1:test", session=telegram), telegram, backend)


@pytest.fixture
def customer(backend):
    return _chat(backend, customer_routers(APP_URL))


@pytest.fixture
def store():
    return DictStore()


@pytest.fixture
def courier(backend, store):
    return _chat(backend, courier_routers(APP_URL), live=lambda api: LiveLocations(api, store))


