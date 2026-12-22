from __future__ import annotations

import secrets

from django.db import models

from apps.common.models import UUIDModel
from apps.orders.models import PaymentMethod, PaymentStatus


def _merchant_trans_id() -> str:
    return secrets.token_hex(10)


class Payment(UUIDModel):
    """Source of truth for money. One payment per order attempt."""

    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="payments")
    method = models.CharField(max_length=8, choices=PaymentMethod.choices)
    status = models.CharField(max_length=16, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID, db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="UZS")
    merchant_trans_id = models.CharField(max_length=40, unique=True, default=_merchant_trans_id)
    provider_trans_id = models.CharField(max_length=64, null=True, blank=True, unique=True)
    provider_payment_id = models.CharField(max_length=64, blank=True, help_text="click_paydoc_id")
    paid_at = models.DateTimeField(null=True, blank=True)
    collected_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.PROTECT, related_name="collected_payments",
        help_text="Courier who collected cash",
    )
    collected_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)
    refund_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True, help_text="Current payment attempt of the order")

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["order"], condition=models.Q(is_active=True), name="one_active_payment_per_order"),
        ]


class PaymentEvent(models.Model):
    """Append-only audit trail for every payment state change and callback."""

    id = models.BigAutoField(primary_key=True)
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name="events")
    event = models.CharField(max_length=48)
    previous_status = models.CharField(max_length=16, blank=True)
    new_status = models.CharField(max_length=16, blank=True)
    actor = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class ClickTransaction(models.Model):
    """One row per Click ``click_trans_id``; its integer PK is ``merchant_prepare_id``."""

    class State(models.TextChoices):
        PREPARED = "PREPARED"
        CONFIRMED = "CONFIRMED"
        CANCELLED = "CANCELLED"

    id = models.BigAutoField(primary_key=True)
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="click_transactions")
    click_trans_id = models.BigIntegerField(unique=True)
    click_paydoc_id = models.BigIntegerField(null=True)
    service_id = models.BigIntegerField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    state = models.CharField(max_length=10, choices=State.choices, default=State.PREPARED)
    error_code = models.IntegerField(default=0)
    prepared_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
