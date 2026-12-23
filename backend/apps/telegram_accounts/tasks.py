from __future__ import annotations

import logging

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role
from apps.notifications.models import Notification

from .client import OutgoingMessage, TelegramBlocked, TelegramError, TelegramRetry, get_telegram_client
from .messages import OFFER_CLOSED, render, render_offer
from .models import BotKind, TelegramAccount, TelegramDelivery, TelegramOfferMessage
from .services import account_for

logger = logging.getLogger(__name__)
BOT_BY_ROLE = {Role.CUSTOMER: BotKind.CUSTOMER, Role.COURIER: BotKind.COURIER}


def _finish(delivery: TelegramDelivery, status: str, *, message_id: int | None = None, error: str = "") -> None:
    delivery.status, delivery.message_id, delivery.error = status, message_id, error[:255]
    delivery.save(update_fields=["status", "message_id", "error", "updated_at"])


# Telegram allows about 30 messages per second per bot.
@shared_task(bind=True, ignore_result=True, max_retries=8, rate_limit="25/s")
def send_telegram_notification(self, notification_id: str) -> None:
    """Send one notification at most once. The row lock covers concurrent and repeated runs."""
    n = Notification.objects.select_related("user").filter(pk=notification_id).first()
    bot = BOT_BY_ROLE.get(n.user.role) if n else None
    if bot is None:
        return
    TelegramDelivery.objects.get_or_create(notification=n)
    try:
        with transaction.atomic():
            delivery = TelegramDelivery.objects.select_for_update().get(notification=n)
            if delivery.status != TelegramDelivery.Status.PENDING:
                return
            account = account_for(n.user_id, bot)
            rendered = render(n) if account else None
            if rendered is None:
                _finish(delivery, TelegramDelivery.Status.SKIPPED)
                return
            text, markup = rendered
            try:
                message_id = get_telegram_client().send(bot, OutgoingMessage(account.telegram_id, text, markup))
            except TelegramBlocked as exc:
                TelegramAccount.objects.filter(pk=account.pk).update(is_blocked=True)
                _finish(delivery, TelegramDelivery.Status.SKIPPED, error=str(exc))
            except TelegramError as exc:
                logger.error("Telegram rejected a notification", extra={"notification_id": notification_id, "error": str(exc)})
                _finish(delivery, TelegramDelivery.Status.FAILED, error=str(exc))
            else:
                _finish(delivery, TelegramDelivery.Status.SENT, message_id=message_id)
    except TelegramRetry as exc:
        if self.request.retries >= self.max_retries:
            TelegramDelivery.objects.filter(notification=n).update(status=TelegramDelivery.Status.FAILED, error=str(exc)[:255])
            return
        raise self.retry(exc=exc, countdown=max(exc.retry_after, 2**self.request.retries)) from exc


@shared_task(bind=True, ignore_result=True, max_retries=2)
def send_courier_offer(self, offer_id: str) -> None:
    from apps.dispatch.models import DispatchOffer
    from apps.dispatch.services import offer_payload

    offer = DispatchOffer.objects.filter(pk=offer_id, status=DispatchOffer.Status.PENDING, expires_at__gt=timezone.now()).first()
    account = account_for(offer.courier_id, BotKind.COURIER) if offer else None
    if account is None or TelegramOfferMessage.objects.filter(offer=offer).exists():
        return
    text, markup = render_offer(offer_payload(offer))
    try:
        message_id = get_telegram_client().send(BotKind.COURIER, OutgoingMessage(account.telegram_id, text, markup))
    except TelegramBlocked:
        TelegramAccount.objects.filter(pk=account.pk).update(is_blocked=True)
        return
    except TelegramError as exc:
        logger.error("Telegram rejected an offer", extra={"offer_id": offer_id, "error": str(exc)})
        return
    except TelegramRetry as exc:
        raise self.retry(exc=exc, countdown=min(exc.retry_after, 5)) from exc
    TelegramOfferMessage.objects.create(offer=offer, chat_id=account.telegram_id, message_id=message_id)
    # The offer may have been closed while the message was being sent.
    close_offer_message(offer_id)


@shared_task(ignore_result=True)
def close_offer_message(offer_id: str) -> None:
    """Replace the buttons of an offer that can no longer be accepted."""
    msg = TelegramOfferMessage.objects.select_related("offer").filter(offer_id=offer_id, closed_at__isnull=True).first()
    text = OFFER_CLOSED.get(msg.offer.status) if msg else None
    if text is None:
        return
    try:
        get_telegram_client().edit(BotKind.COURIER, msg.chat_id, msg.message_id, text)
    except (TelegramError, TelegramRetry):
        logger.info("Offer message could not be closed", extra={"offer_id": offer_id})
    TelegramOfferMessage.objects.filter(pk=msg.pk).update(closed_at=timezone.now())
