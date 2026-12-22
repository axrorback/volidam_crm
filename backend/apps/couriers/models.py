from django.contrib.gis.db import models as gis_models
from django.db import models

from apps.common.models import UUIDModel


class CourierProfile(UUIDModel):
    user = models.OneToOneField("accounts.User", on_delete=models.CASCADE, related_name="courier_profile")
    is_authorized = models.BooleanField(default=True, help_text="Only authorized couriers can log in and work")
    authorized_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    working_since = models.DateField(null=True, blank=True)
    vehicle_type = models.CharField(max_length=32, blank=True)
    vehicle_capacity_liters = models.PositiveIntegerField(null=True, blank=True)
    max_active_orders = models.PositiveSmallIntegerField(null=True, blank=True)

    is_online = models.BooleanField(default=False, db_index=True)
    last_online_at = models.DateTimeField(null=True, blank=True)
    last_location = gis_models.PointField(geography=True, srid=4326, null=True, blank=True)
    last_location_accuracy = models.FloatField(null=True, blank=True)
    last_location_at = models.DateTimeField(null=True, blank=True)
    last_persisted_location_at = models.DateTimeField(null=True, blank=True)

    total_delivered = models.PositiveIntegerField(default=0)
    total_failed = models.PositiveIntegerField(default=0)
    total_cancelled = models.PositiveIntegerField(default=0)
    total_delivery_seconds = models.PositiveBigIntegerField(default=0)
    rating = models.DecimalField(max_digits=3, decimal_places=2, null=True, blank=True)
    inactive_alerted_at = models.DateTimeField(null=True, blank=True)

    @property
    def average_delivery_seconds(self) -> int | None:
        return self.total_delivery_seconds // self.total_delivered if self.total_delivered else None


class CourierShift(UUIDModel):
    courier = models.ForeignKey(CourierProfile, on_delete=models.CASCADE, related_name="shifts")
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    end_reason = models.CharField(max_length=32, blank=True)

    class Meta:
        ordering = ["-started_at"]
        constraints = [
            models.UniqueConstraint(fields=["courier"], condition=models.Q(ended_at__isnull=True), name="one_open_shift_per_courier"),
        ]


class CourierLocation(models.Model):
    """Sampled location history, retained for ``location_retention_days``."""

    id = models.BigAutoField(primary_key=True)
    courier = models.ForeignKey(CourierProfile, on_delete=models.CASCADE, related_name="locations")
    shift = models.ForeignKey(CourierShift, null=True, on_delete=models.SET_NULL, related_name="+")
    location = gis_models.PointField(geography=True, srid=4326)
    accuracy = models.FloatField(null=True)
    speed = models.FloatField(null=True)
    heading = models.FloatField(null=True)
    recorded_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=["courier", "-recorded_at"])]
