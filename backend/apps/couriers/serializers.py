from rest_framework import serializers

from apps.accounts.phone import PhoneNumberField
from apps.common.geo import point_to_dict
from apps.delivery.selectors import customer_notes
from apps.orders.models import TRACKABLE_COURIER_STATUSES, Order, PaymentMethod, PaymentStatus
from apps.payments.balance import cash_due, customer_balance

from .models import CourierProfile, CourierShift


class CourierProfileSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="user.id", read_only=True)
    profile_id = serializers.UUIDField(source="id", read_only=True)
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    phone = serializers.CharField(source="user.phone", read_only=True)
    is_active = serializers.BooleanField(source="user.is_active", read_only=True)
    last_location = serializers.SerializerMethodField()
    average_delivery_seconds = serializers.IntegerField(read_only=True)
    active_orders = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = CourierProfile
        fields = [
            "id", "profile_id", "full_name", "phone", "is_active", "is_authorized", "working_since", "vehicle_type",
            "vehicle_capacity_liters", "max_active_orders", "is_online", "last_online_at", "last_location",
            "last_location_at", "total_delivered", "total_failed", "total_cancelled", "average_delivery_seconds",
            "rating", "active_orders",
        ]

    def get_last_location(self, obj):
        return point_to_dict(obj.last_location)


class CourierCreateSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, min_length=2)
    phone = PhoneNumberField()
    vehicle_type = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    vehicle_capacity_liters = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    max_active_orders = serializers.IntegerField(min_value=1, max_value=50, required=False, allow_null=True)


class CourierUpdateSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", required=False)

    class Meta:
        model = CourierProfile
        fields = ["full_name", "vehicle_type", "vehicle_capacity_liters", "max_active_orders"]

    def update(self, instance, validated_data):
        user_data = validated_data.pop("user", {})
        if "full_name" in user_data:
            instance.user.full_name = user_data["full_name"]
            instance.user.save(update_fields=["full_name"])
        return super().update(instance, validated_data)


class ShiftSerializer(serializers.ModelSerializer):
    duration_seconds = serializers.SerializerMethodField()

    class Meta:
        model = CourierShift
        fields = ["id", "started_at", "ended_at", "end_reason", "duration_seconds"]

    def get_duration_seconds(self, obj) -> int:
        from django.utils import timezone

        return int(((obj.ended_at or timezone.now()) - obj.started_at).total_seconds())


class LocationUpdateSerializer(serializers.Serializer):
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)
    accuracy = serializers.FloatField(min_value=0, required=False, allow_null=True)
    speed = serializers.FloatField(required=False, allow_null=True)
    heading = serializers.FloatField(required=False, allow_null=True, min_value=0, max_value=360)
    timestamp = serializers.DateTimeField(required=False)


class CourierOrderSerializer(serializers.ModelSerializer):
    """What a courier sees about an assigned order (minimal personal data)."""

    customer = serializers.SerializerMethodField()
    items = serializers.SerializerMethodField()
    destination = serializers.SerializerMethodField()
    warehouse = serializers.SerializerMethodField()
    settlement = serializers.SerializerMethodField()
    customer_notes = serializers.SerializerMethodField()
    courier_note = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id", "order_number", "status", "customer", "delivery_address", "destination", "warehouse", "items",
            "total_amount", "currency", "payment_method", "payment_status", "notes", "total_volume_liters",
            "delivery_review", "accepted_at", "picked_up_at", "delivered_at", "created_at",
            "settlement", "customer_notes", "courier_note",
        ]

    def get_customer(self, obj):
        from .views import COURIER_CONTACT_STATUSES

        data = {"full_name": obj.customer.full_name}
        if obj.status in COURIER_CONTACT_STATUSES:
            data["phone"] = obj.customer.phone
        return data

    def get_settlement(self, obj):
        """Cash for this order. The balance is private, so it is shown only while the courier handles the order."""
        payment = next((p for p in obj.payments.all() if p.is_active), None)
        balance = customer_balance(obj.customer_id) if obj.status in TRACKABLE_COURIER_STATUSES else None
        unpaid = obj.payment_method == PaymentMethod.CASH and obj.payment_status != PaymentStatus.PAID
        return {
            "collected": str(payment.collected_amount) if payment and payment.collected_amount is not None else None,
            "balance": str(balance) if balance is not None else None,
            "due": str(cash_due(obj.total_amount, balance or 0)) if unpaid else "0.00",
        }

    def get_customer_notes(self, obj):
        return customer_notes(obj.customer_id, exclude_order=obj.pk) if obj.status in TRACKABLE_COURIER_STATUSES else []

    def get_courier_note(self, obj) -> str:
        return next((p.courier_note for p in obj.delivery_proofs.all() if p.courier_note), "")

    def get_items(self, obj):
        return [{"product_name": i.product_name, "volume_liters": str(i.volume_liters), "quantity": i.quantity} for i in obj.items.all()]

    def get_destination(self, obj):
        return point_to_dict(obj.delivery_location)

    def get_warehouse(self, obj):
        if not obj.warehouse_id:
            return None
        w = obj.warehouse
        return {"id": str(w.id), "name": w.name, "address": w.address, "requires_pickup": w.requires_pickup, **point_to_dict(w.location)}


class CashCollectedSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)


class ReleaseSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255)


class RejectOfferSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
