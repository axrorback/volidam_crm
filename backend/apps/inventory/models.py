from django.contrib.gis.db import models as gis_models
from django.db import models
from django.db.models import F, Q

from apps.common.models import UUIDModel


class Warehouse(UUIDModel):
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=20, unique=True)
    address = models.CharField(max_length=300, blank=True)
    location = gis_models.PointField(geography=True, srid=4326)
    phone = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)
    requires_pickup = models.BooleanField(default=True, help_text="Couriers must pick up goods here before delivery.")

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Stock(UUIDModel):
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, related_name="stocks")
    product = models.ForeignKey("catalog.Product", on_delete=models.CASCADE, related_name="stocks")
    quantity = models.IntegerField(default=0, help_text="Physical units on hand")
    reserved = models.IntegerField(default=0, help_text="Units reserved by open orders")
    low_stock_threshold = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["warehouse", "product"], name="uniq_stock_per_warehouse"),
            models.CheckConstraint(condition=Q(quantity__gte=0), name="stock_quantity_non_negative"),
            models.CheckConstraint(condition=Q(reserved__gte=0), name="stock_reserved_non_negative"),
            models.CheckConstraint(condition=Q(reserved__lte=F("quantity")), name="stock_reserved_lte_quantity"),
        ]

    @property
    def available(self) -> int:
        return self.quantity - self.reserved


class StockMovement(models.Model):
    class Type(models.TextChoices):
        RECEIVE = "RECEIVE", "Stock received"
        ISSUE = "ISSUE", "Issued to courier for an order"
        ADJUST = "ADJUST", "Manual adjustment"
        DAMAGE = "DAMAGE", "Damaged / written off"
        RETURN = "RETURN", "Returned to warehouse"
        RESERVE = "RESERVE", "Reserved for order"
        RELEASE = "RELEASE", "Reservation released"
        MANUAL_ISSUE = "MANUAL_ISSUE", "Manual issue"

    id = models.BigAutoField(primary_key=True)
    stock = models.ForeignKey(Stock, on_delete=models.PROTECT, related_name="movements")
    movement_type = models.CharField(max_length=16, choices=Type.choices, db_index=True)
    quantity_delta = models.IntegerField(default=0)
    reserved_delta = models.IntegerField(default=0)
    quantity_after = models.IntegerField()
    reserved_after = models.IntegerField()
    order = models.ForeignKey("orders.Order", null=True, blank=True, on_delete=models.SET_NULL, related_name="stock_movements")
    actor = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
