from rest_framework import serializers

from apps.common.validators import validate_image_upload

from .models import Advertisement


class BannerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Advertisement
        fields = ["id", "title", "description", "image", "target_type", "target_value", "priority"]


class AdminAdvertisementSerializer(serializers.ModelSerializer):
    is_active = serializers.BooleanField(default=True)
    class Meta:
        model = Advertisement
        fields = [
            "id", "title", "description", "image", "target_type", "target_value", "starts_at", "ends_at", "audience",
            "selected_users", "is_active", "priority", "impressions", "clicks", "created_at",
        ]
        read_only_fields = ["id", "impressions", "clicks", "created_at"]

    def validate_image(self, value):
        if value:
            validate_image_upload(value)
        return value

    def validate(self, attrs):
        starts = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        ends = attrs.get("ends_at", getattr(self.instance, "ends_at", None))
        if starts and ends and ends <= starts:
            raise serializers.ValidationError({"ends_at": "End date must be after start date."})
        return attrs
