"""SMS provider abstraction.

Providers must never log the message body because it contains the OTP.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

import requests
from django.conf import settings
from django.core.cache import cache
from django.utils.module_loading import import_string

logger = logging.getLogger(__name__)


@dataclass
class SMSResult:
    ok: bool
    provider_message_id: str = ""
    error: str = ""


class BaseSMSProvider:
    name = "base"

    def send(self, phone: str, message: str) -> SMSResult:  # pragma: no cover - interface
        raise NotImplementedError


class ConsoleSMSProvider(BaseSMSProvider):
    """Development provider: prints the message to stdout (never to logs)."""

    name = "console"

    def send(self, phone: str, message: str) -> SMSResult:
        if not settings.DEBUG:
            logger.error("ConsoleSMSProvider used with DEBUG=False; message not delivered")
            return SMSResult(ok=False, error="console provider disabled outside DEBUG")
        print(f"[DEV SMS] to={phone} message={message}", flush=True)  # noqa: T201
        return SMSResult(ok=True, provider_message_id="console")


class InMemorySMSProvider(BaseSMSProvider):
    """Test provider that keeps messages in memory."""

    name = "memory"
    outbox: list[tuple[str, str]] = []

    def send(self, phone: str, message: str) -> SMSResult:
        InMemorySMSProvider.outbox.append((phone, message))
        return SMSResult(ok=True, provider_message_id=f"mem-{len(self.outbox)}")


def _reason(resp: requests.Response) -> str:
    """Eskiz's own explanation, with digits hidden in case it quotes the message."""
    try:
        message = resp.json().get("message", "")
    except (ValueError, AttributeError):
        return ""
    return re.sub(r"\d", "*", str(message))[:200]


class EskizSMSProvider(BaseSMSProvider):
    """Eskiz.uz SMS gateway (https://documenter.getpostman.com/view/663428/RzfmES4z).

    Requires ESKIZ_EMAIL / ESKIZ_PASSWORD and an approved sender + message template.
    """

    name = "eskiz"
    TOKEN_CACHE_KEY = "sms:eskiz:token"

    def _token(self, force: bool = False) -> str:
        token = None if force else cache.get(self.TOKEN_CACHE_KEY)
        if token:
            return token
        resp = requests.post(
            f"{settings.ESKIZ_BASE_URL}/auth/login",
            data={"email": settings.ESKIZ_EMAIL, "password": settings.ESKIZ_PASSWORD},
            timeout=10,
        )
        resp.raise_for_status()
        token = resp.json()["data"]["token"]
        cache.set(self.TOKEN_CACHE_KEY, token, 60 * 60 * 24 * 25)
        return token

    def send(self, phone: str, message: str) -> SMSResult:
        payload = {"mobile_phone": phone.lstrip("+"), "message": message, "from": settings.ESKIZ_SENDER}
        try:
            for attempt in range(2):
                resp = requests.post(
                    f"{settings.ESKIZ_BASE_URL}/message/sms/send",
                    data=payload,
                    headers={"Authorization": f"Bearer {self._token(force=attempt > 0)}"},
                    timeout=10,
                )
                if resp.status_code == 401 and attempt == 0:
                    continue
                break
            if resp.status_code >= 400:
                return SMSResult(ok=False, error=f"HTTP {resp.status_code} {_reason(resp)}".strip())
            return SMSResult(ok=True, provider_message_id=str(resp.json().get("id", "")))
        except requests.HTTPError as exc:  # only the login raises it
            return SMSResult(ok=False, error=f"login: HTTP {exc.response.status_code}")
        except (requests.RequestException, KeyError, ValueError) as exc:
            return SMSResult(ok=False, error=type(exc).__name__)


def get_sms_provider() -> BaseSMSProvider:
    return import_string(settings.SMS_BACKEND)()
