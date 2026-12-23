from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import UUIDModel


class Rating(UUIDModel):
    """A customer's score for one delivered order."""

    order = models.OneToOneField("orders.Order", on_delete=models.CASCADE, related_name="rating")
    customer = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="given_ratings")
    courier = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="received_ratings")
    stars = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.CheckConstraint(condition=models.Q(stars__gte=1, stars__lte=5), name="rating_stars_1_to_5")]
