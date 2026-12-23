from django.contrib.gis.db import models as gis_models
from django.db import models

from apps.common.models import UUIDModel


def _private_storage():
    from django.core.files.storage import storages

    return storages["private"]


class VerificationResult(models.TextChoices):
    VERIFIED = "VERIFIED", "Within normal threshold"
    WARNING = "WARNING", "Beyond warning threshold (flagged)"
    CRITICAL = "CRITICAL", "Beyond critical threshold"
    NOT_CHECKED = "NOT_CHECKED", "Location was not asked for"
    LOW_ACCURACY = "LOW_ACCURACY", "GPS accuracy too poor to judge"


class ReviewStatus(models.TextChoices):
    NOT_REQUIRED = "NOT_REQUIRED"
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class DeliveryProof(UUIDModel):
    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="delivery_proofs")
    courier = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="delivery_proofs")
    photo = models.ImageField(upload_to="delivery-proofs/%Y/%m/", storage=_private_storage, blank=True)
    captured_location = gis_models.PointField(geography=True, srid=4326, null=True, blank=True)
    gps_accuracy = models.FloatField(null=True)
    captured_at = models.DateTimeField()
    server_received_at = models.DateTimeField(auto_now_add=True)
    distance_m = models.FloatField(null=True, blank=True)
    result = models.CharField(max_length=16, choices=VerificationResult.choices, db_index=True)
    review_status = models.CharField(max_length=16, choices=ReviewStatus.choices, default=ReviewStatus.NOT_REQUIRED, db_index=True)
    reviewed_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_comment = models.CharField(max_length=500, blank=True)
    courier_note = models.CharField(max_length=500, blank=True)
    capture_source = models.CharField(max_length=16, default="camera", help_text="camera or telegram")
    device_info = models.JSONField(default=dict, blank=True)
    photo_sha256 = models.CharField(max_length=64, db_index=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
