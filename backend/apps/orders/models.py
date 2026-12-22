from __future__ import annotations

from django.contrib.gis.db import models as gis_models
from django.db import models
from django.db.models import Q

from apps.common.models import UUIDModel


class OrderStatus(models.TextChoices):
    PENDING_PAYMENT = "PENDING_PAYMENT", "Pending payment"
    CONFIRMED = "CONFIRMED", "Confirmed"
    PREPARING = "PREPARING", "Preparing"
    READY_FOR_DISPATCH = "READY_FOR_DISPATCH", "Ready for dispatch"
    ASSIGNED = "ASSIGNED", "Assigned"
    ACCEPTED = "ACCEPTED", "Accepted by courier"
    PICKED_UP = "PICKED_UP", "Picked up"
    ON_THE_WAY = "ON_THE_WAY", "On the way"
    DELIVERED = "DELIVERED", "Delivered"
    CANCELLED = "CANCELLED", "Cancelled"
    FAILED_DELIVERY = "FAILED_DELIVERY", "Failed delivery"
    RETURNED = "RETURNED", "Returned"


ACTIVE_COURIER_STATUSES = (OrderStatus.ASSIGNED, OrderStatus.ACCEPTED, OrderStatus.PICKED_UP, OrderStatus.ON_THE_WAY)
TRACKABLE_COURIER_STATUSES = (OrderStatus.ACCEPTED, OrderStatus.PICKED_UP, OrderStatus.ON_THE_WAY)
FINAL_STATUSES = (OrderStatus.DELIVERED, OrderStatus.CANCELLED, OrderStatus.RETURNED)


class PaymentMethod(models.TextChoices):
    CASH = "CASH", "Cash"
    CLICK = "CLICK", "Click"


class PaymentStatus(models.TextChoices):
    UNPAID = "UNPAID", "Unpaid"
    PENDING = "PENDING", "Pending"
    PAID = "PAID", "Paid"
    FAILED = "FAILED", "Failed"
    CANCELLED = "CANCELLED", "Cancelled"
    REFUND_PENDING = "REFUND_PENDING", "Refund pending"
    REFUNDED = "REFUNDED", "Refunded"


class DeliveryReview(models.TextChoices):
    NONE = "NONE", "Not required"
    PENDING = "PENDING", "Pending admin review"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"


class OrderNumberSequence(models.Model):
    period = models.CharField(max_length=8, primary_key=True)
    last_value = models.PositiveIntegerField(default=0)


class Order(UUIDModel):
    order_number = models.CharField(max_length=32, unique=True)
    customer = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="orders")
    courier = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, null=True, blank=True, related_name="courier_orders"
    )
    warehouse = models.ForeignKey("inventory.Warehouse", on_delete=models.PROTECT, null=True, blank=True, related_name="orders")

    delivery_address = models.JSONField(help_text="Immutable snapshot of the confirmed address")
    delivery_location = gis_models.PointField(geography=True, srid=4326)
    address_confirmed_at = models.DateTimeField()
    checkout_location = gis_models.PointField(geography=True, srid=4326, null=True, blank=True)
    checkout_distance_m = models.FloatField(null=True, blank=True)

    subtotal = models.DecimalField(max_digits=14, decimal_places=2)
    discount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    delivery_fee = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="UZS")
    total_volume_liters = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    payment_method = models.CharField(max_length=8, choices=PaymentMethod.choices)
    payment_status = models.CharField(max_length=16, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID)
    status = models.CharField(max_length=24, choices=OrderStatus.choices, db_index=True)
    notes = models.CharField(max_length=500, blank=True)

    assigned_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    picked_up_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=255, blank=True)
    failure_reason = models.CharField(max_length=64, blank=True)

    delivery_review = models.CharField(max_length=10, choices=DeliveryReview.choices, default=DeliveryReview.NONE)
    is_flagged = models.BooleanField(default=False, db_index=True)
    dispatch_attempts = models.PositiveIntegerField(default=0)
    last_dispatch_at = models.DateTimeField(null=True, blank=True)
    no_courier_alerted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["customer", "-created_at"]),
            models.Index(fields=["courier", "status"]),
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["payment_method", "payment_status"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(total_amount__gte=0), name="order_total_non_negative"),
            models.CheckConstraint(
                condition=~Q(status__in=["ASSIGNED", "ACCEPTED", "PICKED_UP", "ON_THE_WAY", "DELIVERED"]) | Q(courier__isnull=False),
                name="courier_required_for_courier_statuses",
            ),
        ]

    def __str__(self) -> str:
        return self.order_number

    @property
    def is_final(self) -> bool:
        return self.status in FINAL_STATUSES


class OrderItem(models.Model):
    id = models.BigAutoField(primary_key=True)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("catalog.Product", on_delete=models.SET_NULL, null=True, related_name="+")
    product_name = models.CharField(max_length=200)
    sku = models.CharField(max_length=64)
    volume_liters = models.DecimalField(max_digits=7, decimal_places=2)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    original_unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField()
    total_price = models.DecimalField(max_digits=14, decimal_places=2)

    @property
    def product_id_value(self):
        return self.product_id


class OrderStatusHistory(models.Model):
    id = models.BigAutoField(primary_key=True)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="history")
    previous_status = models.CharField(max_length=24, blank=True)
    new_status = models.CharField(max_length=24)
    actor = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    actor_role = models.CharField(max_length=16, blank=True)
    comment = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
