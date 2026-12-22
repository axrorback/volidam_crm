"""Server-side validation of Telegram Mini App ``initData``.

https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl


class InvalidInitData(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class TelegramUser:
    id: int
    first_name: str = ""
    username: str = ""


def sign(fields: dict[str, str], bot_token: str) -> str:
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    return hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()


def validate(init_data: str, bot_token: str, max_age: int) -> TelegramUser:
    if not bot_token:
        raise InvalidInitData("Bot token is not configured")
    pairs = parse_qsl(init_data, keep_blank_values=True)
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise InvalidInitData("Duplicate fields")
    received = fields.pop("hash", "")
    if not received or not hmac.compare_digest(sign(fields, bot_token).encode(), received.encode()):
        raise InvalidInitData("Bad signature")
    try:
        auth_date = int(fields["auth_date"])
        user = json.loads(fields["user"])
        user_id = int(user["id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidInitData("Malformed data") from exc
    now = time.time()
    if auth_date < now - max_age or auth_date > now + 60:
        raise InvalidInitData("Expired")
    return TelegramUser(id=user_id, first_name=str(user.get("first_name", "")), username=str(user.get("username") or ""))
