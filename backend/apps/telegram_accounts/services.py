from __future__ import annotations

from django.db import transaction
from django.db.models import Q

from apps.accounts.models import Role, User
from apps.audit.services import audit
from apps.common.exceptions import ServiceError

from .models import BotKind, TelegramAccount


@transaction.atomic
def link(user: User, bot: str, telegram_id: int, username: str = "") -> TelegramAccount:
    """Bind a Telegram account to ``user`` for one bot.

    The caller must have verified the phone by OTP. The newest verification wins:
    older links of the same phone or the same Telegram account are replaced.
    """
    if user.role != (Role.COURIER if bot == BotKind.COURIER else Role.CUSTOMER):
        raise ServiceError("This account belongs to another application.", "WRONG_APPLICATION", status_code=403)
    User.objects.select_for_update().get(pk=user.pk)
    current = TelegramAccount.objects.filter(bot=bot, user=user, telegram_id=telegram_id).first()
    if current:
        TelegramAccount.objects.filter(pk=current.pk).update(username=username[:64], is_blocked=False)
        current.refresh_from_db()
        return current
    TelegramAccount.objects.filter(bot=bot).filter(Q(user=user) | Q(telegram_id=telegram_id)).delete()
    account = TelegramAccount.objects.create(user=user, bot=bot, telegram_id=telegram_id, username=username[:64])
    audit(user, "telegram.linked", user, metadata={"bot": bot})
    return account


def account_for(user_id, bot: str) -> TelegramAccount | None:
    return TelegramAccount.objects.filter(user_id=user_id, bot=bot, is_blocked=False).first()
