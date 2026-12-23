"""Outgoing Telegram Bot API calls (notifications). Incoming updates are handled by ``bots/``."""

from __future__ import annotations

import itertools
from dataclasses import dataclass

import requests
from django.conf import settings
from django.utils.module_loading import import_string

from .models import BotKind


class TelegramError(Exception):
    """Permanent error: do not retry."""


class TelegramBlocked(TelegramError):
    """The user blocked the bot or deleted the account."""


class TelegramRetry(Exception):
    """Temporary error: retry after ``retry_after`` seconds."""

    def __init__(self, message: str, retry_after: int = 10):
        self.retry_after = retry_after
        super().__init__(message)


@dataclass
class OutgoingMessage:
    chat_id: int
    text: str
    reply_markup: dict | None = None


class HttpTelegramClient:
    def _call(self, bot: str, method: str, payload: dict) -> dict:
        token = settings.COURIER_BOT_TOKEN if bot == BotKind.COURIER else settings.CUSTOMER_BOT_TOKEN
        if not token:
            raise TelegramError("bot_token_not_configured")
        try:
            resp = requests.post(f"{settings.TELEGRAM_API_BASE}/bot{token}/{method}", json=payload, timeout=10)
            body = resp.json()
        except (requests.RequestException, ValueError) as exc:
            # The exception text contains the URL with the token: keep only its type.
            raise TelegramRetry(type(exc).__name__) from None
        if body.get("ok"):
            return body["result"]
        description = str(body.get("description", ""))[:200]
        if resp.status_code == 429:
            raise TelegramRetry(description, int(body.get("parameters", {}).get("retry_after", 5)))
        if resp.status_code >= 500:
            raise TelegramRetry(description)
        if resp.status_code == 403:
            raise TelegramBlocked(description)
        raise TelegramError(description)

    def send(self, bot: str, message: OutgoingMessage) -> int:
        payload = {"chat_id": message.chat_id, "text": message.text, "parse_mode": "HTML", "link_preview_options": {"is_disabled": True}}
        if message.reply_markup:
            payload["reply_markup"] = message.reply_markup
        return self._call(bot, "sendMessage", payload)["message_id"]

    def edit(self, bot: str, chat_id: int, message_id: int, text: str) -> None:
        self._call(bot, "editMessageText", {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": "HTML"})


class InMemoryTelegramClient:
    """Test double."""

    SENT: list[tuple[str, OutgoingMessage]] = []
    EDITED: list[tuple] = []
    FAIL_WITH: list[Exception] = []
    _ids = itertools.count(1)

    def send(self, bot: str, message: OutgoingMessage) -> int:
        if self.FAIL_WITH:
            raise self.FAIL_WITH.pop(0)
        self.SENT.append((bot, message))
        return next(self._ids)

    def edit(self, bot: str, chat_id: int, message_id: int, text: str) -> None:
        self.EDITED.append((bot, chat_id, message_id, text))

    @classmethod
    def reset(cls) -> None:
        for store in (cls.SENT, cls.EDITED, cls.FAIL_WITH):
            store.clear()


def get_telegram_client():
    return import_string(settings.TELEGRAM_BACKEND)()
