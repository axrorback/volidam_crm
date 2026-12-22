from django.contrib.gis.db import models as gis_models
from django.db import models

from apps.common.models import UUIDModel


class Address(UUIDModel):
    class Title(models.TextChoices):
        HOME = "HOME", "Home"
        WORK = "WORK", "Work"
        OTHER = "OTHER", "Other"

    customer = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="addresses")
    title = models.CharField(max_length=8, choices=Title.choices, default=Title.HOME)
    label = models.CharField(max_length=64, blank=True, help_text="Custom name for OTHER addresses")
    location = gis_models.PointField(geography=True, srid=4326)
    gps_accuracy = models.FloatField(null=True, blank=True)
    full_address = models.CharField(max_length=500)
    entrance = models.CharField(max_length=20, blank=True)
    floor = models.CharField(max_length=20, blank=True)
    apartment = models.CharField(max_length=20, blank=True)
    instructions = models.CharField(max_length=500, blank=True)
    is_default = models.BooleanField(default=False)
    is_deleted = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_default", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer"], condition=models.Q(is_default=True, is_deleted=False), name="one_default_address"
            )
        ]

    @property
    def latitude(self) -> float:
        return self.location.y

    @property
    def longitude(self) -> float:
        return self.location.x

    def snapshot(self) -> dict:
        return {
            "address_id": str(self.id),
            "title": self.title,
            "label": self.label,
            "full_address": self.full_address,
            "entrance": self.entrance,
            "floor": self.floor,
            "apartment": self.apartment,
            "instructions": self.instructions,
            "latitude": self.latitude,
            "longitude": self.longitude,
        }
