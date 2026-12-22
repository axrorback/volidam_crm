from __future__ import annotations

from django.db import models

from apps.common.models import UUIDModel
from apps.orders.models import PaymentMethod, PaymentStatus


class Payment(UUIDModel):
    """Source of truth for money. One payment per order attempt."""

    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="payments")
    method = models.CharField(max_length=8, choices=PaymentMethod.choices)
    status = models.CharField(max_length=16, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID, db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="UZS")
    # Filled when the external Click API creates the payment.
    external_service_id = models.CharField(max_length=64, blank=True, help_text="Identifier sent to the Click API")
    provider_order_id = models.CharField(max_length=64, null=True, blank=True, unique=True, help_text="Order id issued by the Click API")
    payment_url = models.URLField(max_length=1000, blank=True)
    provider_response = models.JSONField(default=dict, blank=True)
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
    """Append-only audit trail for every payment state change and provider event."""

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
