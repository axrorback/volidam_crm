from __future__ import annotations

import uuid

from django.db import models
from django.utils import timezone


class AppKind(models.TextChoices):
    CUSTOMER = "customer", "Customer app"
    COURIER = "courier", "Courier app"


class OTPChallenge(models.Model):
    """A one-time password sent by SMS. The code itself is never stored."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone = models.CharField(max_length=20, db_index=True)
    app = models.CharField(max_length=16, choices=AppKind.choices)
    code_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=5)
    consumed_at = models.DateTimeField(null=True, blank=True)
    # When False, no SMS was sent (e.g. unauthorized courier number). The API
    # response is identical so the endpoint cannot be used for enumeration.
    deliverable = models.BooleanField(default=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=["phone", "app", "created_at"])]

    @property
    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at


class RegistrationChallenge(models.Model):
    """Short-lived proof that a phone number was verified, used to finish signup."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone = models.CharField(max_length=20)
    token_hash = models.CharField(max_length=128, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class UserSession(models.Model):
    """A device-bound login session that owns a chain of rotated refresh tokens."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="sessions")
    app = models.CharField(max_length=16, default="customer")
    device_id = models.CharField(max_length=128, blank=True)
    platform = models.CharField(max_length=16, blank=True)
    user_agent = models.CharField(max_length=256, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    current_jti = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoke_reason = models.CharField(max_length=64, blank=True)

    class Meta:
        indexes = [models.Index(fields=["user", "revoked_at"])]

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None


class SMSLog(models.Model):
    class Status(models.TextChoices):
        QUEUED = "QUEUED"
        SENT = "SENT"
        FAILED = "FAILED"
        DELIVERED = "DELIVERED"

    id = models.BigAutoField(primary_key=True)
    phone_masked = models.CharField(max_length=20)
    provider = models.CharField(max_length=64)
    purpose = models.CharField(max_length=32, default="otp")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.QUEUED)
    provider_message_id = models.CharField(max_length=128, blank=True)
    error = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
