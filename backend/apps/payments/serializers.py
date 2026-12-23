from rest_framework import serializers

from .models import Payment, PaymentEvent


class PaymentEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentEvent
        fields = ["id", "event", "previous_status", "new_status", "actor", "data", "created_at"]


class PaymentSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source="order.order_number", read_only=True)

    class Meta:
        model = Payment
        fields = [
            "id", "order", "order_number", "method", "status", "amount", "currency", "external_service_id",
            "provider_order_id", "paid_at", "collected_by", "collected_amount", "refunded_at", "refund_amount",
            "failure_reason", "created_at",
        ]


class AdminPaymentSerializer(PaymentSerializer):
    events = PaymentEventSerializer(many=True, read_only=True)
    customer_phone = serializers.CharField(source="order.customer.phone", read_only=True)
    collected_by_name = serializers.CharField(source="collected_by.full_name", default=None, read_only=True)

    class Meta(PaymentSerializer.Meta):
        fields = PaymentSerializer.Meta.fields + ["events", "customer_phone", "collected_by_name"]


class ClickInitializeSerializer(serializers.Serializer):
    order_id = serializers.UUIDField()


class RefundSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    manual = serializers.BooleanField(default=False, help_text="The money was returned (e.g. in the Click cabinet): record the refund as done")
