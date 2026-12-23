from rest_framework import serializers

from apps.accounts.models import Role, User
from apps.accounts.phone import PhoneNumberField
from apps.addresses.serializers import AddressSerializer
from apps.common.models import SystemSettings
from apps.delivery.selectors import customer_notes
from apps.orders.models import Order
from apps.orders.serializers import OrderItemSerializer, OrderStatusHistorySerializer
from apps.payments.balance import customer_balance


class AdminCustomerSerializer(serializers.ModelSerializer):
    order_count = serializers.IntegerField(read_only=True)
    total_spent = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    balance = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = User
        fields = ["id", "phone", "full_name", "is_active", "date_joined", "last_login", "order_count", "total_spent", "balance"]


class AdminCustomerDetailSerializer(AdminCustomerSerializer):
    addresses = serializers.SerializerMethodField()
    courier_notes = serializers.SerializerMethodField()

    class Meta(AdminCustomerSerializer.Meta):
        fields = AdminCustomerSerializer.Meta.fields + ["addresses", "courier_notes"]

    def get_addresses(self, obj):
        return AddressSerializer(obj.addresses.filter(is_deleted=False), many=True).data

    def get_courier_notes(self, obj):
        return customer_notes(obj.pk, limit=20)


class OperatorSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "phone", "full_name", "role", "is_active", "date_joined", "last_login"]


class OperatorCreateSerializer(serializers.Serializer):
    phone = PhoneNumberField()
    full_name = serializers.CharField(max_length=150)
    password = serializers.CharField(min_length=10, write_only=True)
    role = serializers.ChoiceField(choices=[Role.OPERATOR, Role.ADMIN], default=Role.OPERATOR)


class AdminOrderListSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.full_name", read_only=True)
    customer_phone = serializers.CharField(source="customer.phone", read_only=True)
    courier_name = serializers.CharField(source="courier.full_name", default=None, read_only=True)

    class Meta:
        model = Order
        fields = [
            "id", "order_number", "status", "customer", "customer_name", "customer_phone", "courier", "courier_name",
            "payment_method", "payment_status", "total_amount", "currency", "is_flagged", "delivery_review",
            "created_at", "delivered_at",
        ]


class AdminOrderDetailSerializer(AdminOrderListSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    history = OrderStatusHistorySerializer(many=True, read_only=True)
    destination = serializers.SerializerMethodField()
    warehouse_name = serializers.CharField(source="warehouse.name", default=None, read_only=True)
    payments = serializers.SerializerMethodField()
    delivery_proofs = serializers.SerializerMethodField()
    offers = serializers.SerializerMethodField()
    customer_balance = serializers.SerializerMethodField()
    customer_notes = serializers.SerializerMethodField()

    class Meta(AdminOrderListSerializer.Meta):
        fields = AdminOrderListSerializer.Meta.fields + [
            "subtotal", "discount", "delivery_fee", "total_volume_liters", "delivery_address", "destination",
            "checkout_distance_m", "address_confirmed_at", "notes", "warehouse", "warehouse_name", "items", "history",
            "payments", "delivery_proofs", "offers", "accepted_at", "picked_up_at", "cancelled_at", "cancel_reason",
            "failure_reason", "dispatch_attempts", "customer_balance", "customer_notes",
        ]

    def get_destination(self, obj):
        return {"latitude": obj.delivery_location.y, "longitude": obj.delivery_location.x}

    def get_payments(self, obj):
        from apps.payments.serializers import AdminPaymentSerializer

        return AdminPaymentSerializer(obj.payments.all(), many=True).data

    def get_delivery_proofs(self, obj):
        from apps.delivery.serializers import DeliveryProofSerializer

        return DeliveryProofSerializer(obj.delivery_proofs.select_related("courier", "order"), many=True).data

    def get_customer_balance(self, obj) -> str:
        return str(customer_balance(obj.customer_id))

    def get_customer_notes(self, obj):
        return customer_notes(obj.customer_id, exclude_order=obj.pk)

    def get_offers(self, obj):
        return [
            {"id": str(o.id), "courier_id": str(o.courier_id), "courier_name": o.courier.full_name, "kind": o.kind, "status": o.status,
             "is_batch": o.is_batch, "distance_m": o.distance_m, "created_at": o.created_at, "responded_at": o.responded_at, "reject_reason": o.reject_reason}
            for o in obj.dispatch_offers.select_related("courier").order_by("-created_at")[:30]
        ]


class AssignSerializer(serializers.Serializer):
    courier_id = serializers.UUIDField()
    comment = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class StatusActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["preparing", "ready", "returned"])


class SystemSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = SystemSettings
        exclude = ["id"]
        read_only_fields = ["updated_at"]

    def validate_dispatch_radii_km(self, value):
        if not isinstance(value, list) or not value or not all(isinstance(v, (int, float)) and 0 < v <= 50 for v in value):
            raise serializers.ValidationError("Provide a list of radii between 0 and 50 km.")
        return sorted(value)

    def validate(self, attrs):
        normal = attrs.get("delivery_normal_threshold_m", getattr(self.instance, "delivery_normal_threshold_m", 0))
        warning = attrs.get("delivery_warning_threshold_m", getattr(self.instance, "delivery_warning_threshold_m", 0))
        if warning < normal:
            raise serializers.ValidationError({"delivery_warning_threshold_m": "Must be >= normal threshold."})
        return attrs
