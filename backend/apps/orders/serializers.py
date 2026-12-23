from rest_framework import serializers

from apps.common.geo import point_to_dict

from .models import TRACKABLE_COURIER_STATUSES, Order, OrderItem, OrderStatusHistory, PaymentMethod


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = ["id", "product", "product_name", "sku", "volume_liters", "unit_price", "original_unit_price", "quantity", "total_price"]


class OrderStatusHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderStatusHistory
        fields = ["previous_status", "new_status", "actor_role", "comment", "created_at"]


class CourierBriefSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    phone = serializers.CharField()


class OrderListSerializer(serializers.ModelSerializer):
    item_count = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id", "order_number", "status", "payment_method", "payment_status", "total_amount", "currency",
            "item_count", "created_at", "delivered_at",
        ]

    def get_item_count(self, obj) -> int:
        return sum(i.quantity for i in obj.items.all())


class OrderDetailSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    history = OrderStatusHistorySerializer(many=True, read_only=True)
    courier = serializers.SerializerMethodField()
    delivery_point = serializers.SerializerMethodField()
    payment = serializers.SerializerMethodField()
    rating = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id", "order_number", "status", "payment_method", "payment_status", "subtotal", "discount",
            "delivery_fee", "total_amount", "currency", "total_volume_liters", "delivery_address", "delivery_point",
            "notes", "items", "history", "courier", "payment", "created_at", "updated_at", "accepted_at",
            "picked_up_at", "delivered_at", "cancelled_at", "cancel_reason", "rating",
        ]

    def get_courier(self, obj):
        if not obj.courier_id:
            return None
        data = {"id": str(obj.courier.id), "full_name": obj.courier.full_name}
        if obj.status in TRACKABLE_COURIER_STATUSES:  # only while the courier handles this order
            data["phone"] = obj.courier.phone
        return data

    def get_rating(self, obj):
        rating = getattr(obj, "rating", None)
        return {"stars": rating.stars, "comment": rating.comment} if rating else None

    def get_delivery_point(self, obj):
        return point_to_dict(obj.delivery_location)

    def get_payment(self, obj):
        p = next((p for p in obj.payments.all() if p.is_active), None)
        if not p:
            return None
        return {"id": str(p.id), "method": p.method, "status": p.status, "amount": str(p.amount), "paid_at": p.paid_at,
                "collected_amount": str(p.collected_amount) if p.collected_amount is not None else None}


class CheckoutPreviewSerializer(serializers.Serializer):
    address_id = serializers.UUIDField()
    current_latitude = serializers.FloatField(required=False, allow_null=True, min_value=-90, max_value=90)
    current_longitude = serializers.FloatField(required=False, allow_null=True, min_value=-180, max_value=180)


class CheckoutSerializer(CheckoutPreviewSerializer):
    payment_method = serializers.ChoiceField(choices=PaymentMethod.choices)
    address_confirmed = serializers.BooleanField()
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
