from rest_framework import serializers

from apps.common.validators import validate_image_upload

from .models import DeliveryProof


class CompleteDeliverySerializer(serializers.Serializer):
    photo = serializers.ImageField(required=False, allow_null=True)
    cash_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=0, required=False, allow_null=True, default=None,
        help_text="Cash taken from the customer. May differ from the order total",
    )
    latitude = serializers.FloatField(min_value=-90, max_value=90, required=False, allow_null=True, default=None)
    longitude = serializers.FloatField(min_value=-180, max_value=180, required=False, allow_null=True, default=None)
    accuracy = serializers.FloatField(min_value=0, required=False, allow_null=True, default=None)
    captured_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    capture_source = serializers.ChoiceField(choices=["camera", "telegram", "gallery"], default="camera")
    device_info = serializers.JSONField(required=False, default=dict)

    def validate_photo(self, value):
        if value:
            validate_image_upload(value)
        return value


class DeliveryProofSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source="order.order_number", read_only=True)
    courier_name = serializers.CharField(source="courier.full_name", read_only=True)
    captured_latitude = serializers.FloatField(source="captured_location.y", default=None, read_only=True)
    captured_longitude = serializers.FloatField(source="captured_location.x", default=None, read_only=True)
    destination_latitude = serializers.FloatField(source="order.delivery_location.y", read_only=True)
    destination_longitude = serializers.FloatField(source="order.delivery_location.x", read_only=True)
    photo_url = serializers.SerializerMethodField()

    class Meta:
        model = DeliveryProof
        fields = [
            "id", "order", "order_number", "courier", "courier_name", "captured_latitude", "captured_longitude",
            "destination_latitude", "destination_longitude", "gps_accuracy", "captured_at", "server_received_at",
            "distance_m", "result", "review_status", "reviewed_by", "reviewed_at", "review_comment", "courier_note", "photo_url",
        ]

    def get_photo_url(self, obj) -> str | None:
        if not obj.photo:
            return None
        # Never a public URL: an authenticated endpoint streams the file and logs access.
        return f"/api/v1/admin/delivery-proofs/{obj.id}/photo/"


class ReviewSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    comment = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class FailureSerializer(serializers.Serializer):
    reason = serializers.ChoiceField(choices=["CUSTOMER_NOT_FOUND", "CUSTOMER_NO_ANSWER", "CUSTOMER_REFUSED", "ADDRESS_INCORRECT", "OTHER"])
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
