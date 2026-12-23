from __future__ import annotations

import uuid
from decimal import Decimal

from django.core.cache import cache
from django.core.validators import MinValueValidator
from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class UUIDModel(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class SystemSettings(models.Model):
    """Singleton holding operational settings editable from the admin dashboard.

    Every business threshold (dispatch radii, batching limits, GPS thresholds,
    delivery fee...) is stored here so that operators can tune them without a
    deployment.
    """

    class OfflinePolicy(models.TextChoices):
        KEEP = "KEEP", "Courier keeps already accepted orders"
        REASSIGN = "REASSIGN", "Orders not yet picked up are re-dispatched"

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)

    # Pricing
    currency = models.CharField(max_length=3, default="UZS")
    delivery_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("5000"))
    free_delivery_threshold = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0"),
        help_text="Orders with subtotal >= this value get free delivery. 0 disables.",
    )
    min_order_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))

    # Orders & payments
    unpaid_order_ttl_minutes = models.PositiveIntegerField(default=20)
    allow_dispatch_before_click_payment = models.BooleanField(default=False)
    auto_ready_for_dispatch = models.BooleanField(
        default=True, help_text="Confirmed orders move to READY_FOR_DISPATCH automatically."
    )

    # Dispatch
    dispatch_radii_km = models.JSONField(default=list, help_text="Ascending list of search radii, e.g. [1, 2, 5]")
    offer_ttl_seconds = models.PositiveIntegerField(default=60, validators=[MinValueValidator(5)])
    offer_fanout = models.PositiveSmallIntegerField(default=3, validators=[MinValueValidator(1)])
    assignment_accept_timeout_seconds = models.PositiveIntegerField(default=120)
    courier_location_stale_seconds = models.PositiveIntegerField(default=180)
    courier_default_capacity_liters = models.PositiveIntegerField(default=400)
    courier_max_active_orders = models.PositiveSmallIntegerField(default=5)
    score_weight_distance = models.FloatField(default=1.0)
    score_weight_workload = models.FloatField(default=0.5)
    offline_active_order_policy = models.CharField(
        max_length=16, choices=OfflinePolicy.choices, default=OfflinePolicy.KEEP
    )

    # Batching
    batching_enabled = models.BooleanField(default=True)
    batch_max_size = models.PositiveSmallIntegerField(default=3, validators=[MinValueValidator(2)])
    batch_max_point_distance_km = models.FloatField(default=1.0)
    batch_max_additional_minutes = models.FloatField(default=10.0)
    batch_max_bearing_deviation_deg = models.FloatField(default=60.0)
    batch_average_speed_kmh = models.FloatField(default=20.0)

    # Delivery verification (meters)
    delivery_normal_threshold_m = models.PositiveIntegerField(default=100)
    delivery_warning_threshold_m = models.PositiveIntegerField(default=300)
    delivery_critical_requires_review = models.BooleanField(default=True)
    delivery_poor_accuracy_m = models.PositiveIntegerField(default=75)
    delivery_photo_required = models.BooleanField(default=False, help_text="Couriers must attach a photo to complete a delivery")
    delivery_location_required = models.BooleanField(default=False, help_text="Check the courier's GPS position against the address on delivery")
    delivery_photo_max_age_seconds = models.PositiveIntegerField(default=600)

    # Location
    location_min_interval_seconds = models.PositiveIntegerField(default=3)
    location_persist_interval_seconds = models.PositiveIntegerField(default=30)
    location_max_accuracy_m = models.PositiveIntegerField(default=500)
    location_retention_days = models.PositiveIntegerField(default=30)
    courier_inactive_alert_minutes = models.PositiveIntegerField(default=10)

    # Inventory
    default_low_stock_threshold = models.PositiveIntegerField(default=20)

    # Contacts
    support_phone = models.CharField(max_length=20, blank=True, help_text="Shown to customers and couriers")

    updated_at = models.DateTimeField(auto_now=True)

    CACHE_KEY = "system-settings:v3"

    class Meta:
        verbose_name = "system settings"
        verbose_name_plural = "system settings"

    def save(self, *args, **kwargs):
        self.id = 1
        if not self.dispatch_radii_km:
            self.dispatch_radii_km = [1, 2, 5]
        self.dispatch_radii_km = sorted(float(r) for r in self.dispatch_radii_km)
        super().save(*args, **kwargs)
        cache.delete(self.CACHE_KEY)

    @classmethod
    def load(cls) -> SystemSettings:
        obj = cache.get(cls.CACHE_KEY)
        if obj is None:
            obj, _ = cls.objects.get_or_create(id=1, defaults={"dispatch_radii_km": [1, 2, 5]})
            cache.set(cls.CACHE_KEY, obj, 30)
        return obj


class IdempotencyRecord(models.Model):
    """Stores the result of an idempotent client operation (e.g. checkout)."""

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="+")
    scope = models.CharField(max_length=64)
    key = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)
    response_status = models.PositiveSmallIntegerField(null=True)
    response_body = models.JSONField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "scope", "key"], name="uniq_idempotency_key"),
        ]
