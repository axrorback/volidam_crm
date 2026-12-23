from django.db import models

from apps.common.models import UUIDModel


class Advertisement(UUIDModel):
    class TargetType(models.TextChoices):
        NONE = "NONE"
        URL = "URL"
        SCREEN = "SCREEN", "Internal app screen"
        PRODUCT = "PRODUCT"
        CATEGORY = "CATEGORY"

    class Audience(models.TextChoices):
        ALL_CUSTOMERS = "ALL_CUSTOMERS"
        SELECTED_CUSTOMERS = "SELECTED_CUSTOMERS"
        ALL_COURIERS = "ALL_COURIERS"
        SELECTED_COURIERS = "SELECTED_COURIERS"
        EVERYONE = "EVERYONE", "Customers and couriers"

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="ads/")
    target_type = models.CharField(max_length=10, choices=TargetType.choices, default=TargetType.NONE)
    target_value = models.CharField(max_length=500, blank=True, help_text="URL, screen name, product or category id")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    audience = models.CharField(max_length=20, choices=Audience.choices, default=Audience.ALL_CUSTOMERS)
    selected_users = models.ManyToManyField("accounts.User", blank=True, related_name="+")
    is_active = models.BooleanField(default=True)
    priority = models.IntegerField(default=0)
    impressions = models.PositiveIntegerField(default=0)
    clicks = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-priority", "-starts_at"]
        constraints = [models.CheckConstraint(condition=models.Q(ends_at__gt=models.F("starts_at")), name="ad_ends_after_start")]
