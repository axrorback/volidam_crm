from __future__ import annotations

from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class BotKind(models.TextChoices):
    CUSTOMER = "customer", "Customer bot"
    COURIER = "courier", "Courier bot"


class TelegramAccount(UUIDModel):
    """Links a Telegram user to a Volidam user after the phone passed SMS OTP."""

    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="telegram_accounts")
    bot = models.CharField(max_length=16, choices=BotKind.choices)
    telegram_id = models.BigIntegerField(help_text="Private chat id equals the user id")
    username = models.CharField(max_length=64, blank=True)
    is_blocked = models.BooleanField(default=False, help_text="The user blocked the bot")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["bot", "telegram_id"], name="uniq_telegram_per_bot"),
            models.UniqueConstraint(fields=["bot", "user"], name="uniq_user_per_bot"),
        ]


class TelegramDelivery(TimeStampedModel):
    """Delivery state of one notification. The unique link stops duplicate messages."""

    class Status(models.TextChoices):
        PENDING = "PENDING"
        SENT = "SENT"
        SKIPPED = "SKIPPED", "No linked account or bot blocked"
        FAILED = "FAILED"

    id = models.BigAutoField(primary_key=True)
    notification = models.OneToOneField("notifications.Notification", on_delete=models.CASCADE, related_name="telegram_delivery")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING, db_index=True)
    message_id = models.BigIntegerField(null=True, blank=True)
    error = models.CharField(max_length=255, blank=True)


class TelegramOfferMessage(TimeStampedModel):
    """Message that shows a dispatch offer, kept so its buttons can be removed later."""

    id = models.BigAutoField(primary_key=True)
    offer = models.OneToOneField("dispatch.DispatchOffer", on_delete=models.CASCADE, related_name="telegram_message")
    chat_id = models.BigIntegerField()
    message_id = models.BigIntegerField()
    closed_at = models.DateTimeField(null=True, blank=True)
