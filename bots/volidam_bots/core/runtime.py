"""Wiring shared by both bot processes."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from aiogram import BaseMiddleware, Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.storage.base import BaseStorage
from aiogram.types import CallbackQuery, ErrorEvent, InlineKeyboardMarkup, LinkPreviewOptions, Message, TelegramObject

from .api import ApiError, VolidamApi
from .config import BotConfig
from .errors import GENERIC, explain

logger = logging.getLogger(__name__)

HEARTBEAT = Path("/tmp/bot.alive")
HEARTBEAT_SECONDS = 15


class ApiMiddleware(BaseMiddleware):
    """Give every handler an API client bound to the person who wrote."""

    def __init__(self, api: VolidamApi):
        self.api = api

    async def __call__(self, handler: Callable[[TelegramObject, dict], Awaitable[Any]], event: TelegramObject, data: dict) -> Any:
        user = data.get("event_from_user")
        if user is not None:
            data["api"] = self.api.for_user(user.id)
        return await handler(event, data)


async def on_error(event: ErrorEvent) -> bool:
    """No tap or message may end in silence, whatever failed."""
    if isinstance(event.exception, ApiError):
        text = explain(event.exception)
        logger.info("API error: %s", event.exception)
    else:
        text = GENERIC
        logger.exception("Unhandled bot error", exc_info=event.exception)
    update = event.update
    if update.callback_query:
        await update.callback_query.answer(text, show_alert=True)
    elif update.message:
        await update.message.answer(text)
    return True


def build_dispatcher(api: VolidamApi, storage: BaseStorage, *routers, **context) -> Dispatcher:
    dp = Dispatcher(storage=storage, **context)
    dp.message.filter(F.chat.type == "private")
    dp.edited_message.filter(F.chat.type == "private")
    dp.update.outer_middleware(ApiMiddleware(api))
    dp.errors.register(on_error)
    dp.include_routers(*routers)
    return dp


def build_bot(token: str, **kwargs) -> Bot:
    return Bot(token, default=DefaultBotProperties(parse_mode="HTML", link_preview=LinkPreviewOptions(is_disabled=True)), **kwargs)


async def replace(callback: CallbackQuery, text: str, keyboard: InlineKeyboardMarkup | None = None) -> None:
    """Turn the tapped message into ``text``. Messages too old to edit get a new one instead."""
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(text, reply_markup=keyboard)
        except TelegramBadRequest as exc:
            if "not modified" not in str(exc):
                raise
    elif callback.message:
        await callback.message.answer(text, reply_markup=keyboard)


async def set_buttons(callback: CallbackQuery, keyboard: InlineKeyboardMarkup | None) -> None:
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=keyboard)
    elif callback.message and keyboard:
        await callback.message.answer("Tanlang:", reply_markup=keyboard)


async def _beat() -> None:
    """Shows the container health check that the event loop is not stuck."""
    while True:
        HEARTBEAT.touch()
        await asyncio.sleep(HEARTBEAT_SECONDS)


async def _with_heartbeat(main: Awaitable[None]) -> None:
    beat = asyncio.create_task(_beat())
    try:
        await main
    finally:
        beat.cancel()


def run(main: Callable[[BotConfig], Awaitable[None]]) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    asyncio.run(_with_heartbeat(main(BotConfig.from_env())))
