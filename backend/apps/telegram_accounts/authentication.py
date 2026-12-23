"""Authentication for the bot processes.

A bot proves itself with ``X-Bot-Secret`` and names the Telegram user it acts
for in ``X-Telegram-User``. The linked Volidam user then goes through exactly
the same permissions as any other client, so bots need no privileged API.
"""

from __future__ import annotations

import hmac

from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission

from .models import BotKind, TelegramAccount

SECRET_HEADER = "X-Bot-Secret"
USER_HEADER = "X-Telegram-User"


def identify_bot(request) -> str | None:
    provided = request.headers.get(SECRET_HEADER, "")
    if not provided:
        return None
    for kind, secret in ((BotKind.CUSTOMER, settings.CUSTOMER_BOT_API_SECRET), (BotKind.COURIER, settings.COURIER_BOT_API_SECRET)):
        if secret and hmac.compare_digest(provided.encode(), secret.encode()):
            return kind
    raise AuthenticationFailed("Invalid bot credentials.")


def telegram_id_from(request) -> int:
    try:
        return int(request.headers[USER_HEADER])
    except (KeyError, ValueError) as exc:
        raise AuthenticationFailed(f"{USER_HEADER} header is required.") from exc


class BotUserAuthentication(BaseAuthentication):
    def authenticate(self, request):
        kind = identify_bot(request)
        if kind is None:
            return None  # not a bot: fall through to JWT
        request.bot_kind = kind
        account = TelegramAccount.objects.select_related("user").filter(bot=kind, telegram_id=telegram_id_from(request)).first()
        if account is None:
            raise AuthenticationFailed({"code": "telegram_not_linked", "detail": "This Telegram account is not linked."})
        if not account.user.is_active:
            raise AuthenticationFailed({"code": "account_suspended", "detail": "This account is suspended."})
        return account.user, None

    def authenticate_header(self, request) -> str:
        return "Bearer"


class IsBot(BasePermission):
    """Endpoints a bot may call before the Telegram user is linked."""

    def has_permission(self, request, view) -> bool:
        kind = identify_bot(request)
        if kind is None:
            return False
        request.bot_kind = kind
        request.telegram_id = telegram_id_from(request)
        return True
