from django.db import models

from apps.common.models import UUIDModel


class DispatchOffer(UUIDModel):
    """An offer of one order (or a batch of nearby orders) to one courier."""

    class Kind(models.TextChoices):
        OFFER = "OFFER", "Automatic offer"
        ASSIGNMENT = "ASSIGNMENT", "Manual admin assignment"

    class Status(models.TextChoices):
        PENDING = "PENDING"
        ACCEPTED = "ACCEPTED"
        REJECTED = "REJECTED"
        EXPIRED = "EXPIRED"
        SUPERSEDED = "SUPERSEDED", "Taken by another courier / withdrawn"

    courier = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="dispatch_offers")
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.OFFER)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True)
    orders = models.ManyToManyField("orders.Order", through="DispatchOfferOrder", related_name="dispatch_offers")
    is_batch = models.BooleanField(default=False)
    score = models.FloatField(null=True)
    distance_m = models.FloatField(null=True, help_text="Straight-line courier -> first stop distance at offer time")
    route_km = models.FloatField(null=True, help_text="Estimated route length (heuristic, not road distance)")
    estimated_minutes = models.FloatField(null=True)
    radius_km = models.FloatField(null=True)
    expires_at = models.DateTimeField(db_index=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    reject_reason = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["courier", "status"])]


class DispatchOfferOrder(models.Model):
    id = models.BigAutoField(primary_key=True)
    offer = models.ForeignKey(DispatchOffer, on_delete=models.CASCADE, related_name="offer_orders")
    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="offer_links")
    sequence = models.PositiveSmallIntegerField(default=0, help_text="Suggested stop order")

    class Meta:
        ordering = ["sequence"]
        constraints = [models.UniqueConstraint(fields=["offer", "order"], name="uniq_offer_order")]
