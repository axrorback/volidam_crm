from rest_framework import serializers

from apps.common.validators import validate_image_upload

from .models import Broadcast, Device, Notification


class NotificationSerializer(serializers.ModelSerializer):
    is_read = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = ["id", "type", "title", "body", "data", "image_url", "is_read", "read_at", "created_at"]

    def get_is_read(self, obj) -> bool:
        return obj.read_at is not None


class DeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Device
        fields = ["id", "fcm_token", "platform", "app", "device_id", "is_active", "last_seen_at", "created_at"]
        read_only_fields = ["id", "is_active", "last_seen_at", "created_at"]
        extra_kwargs = {"fcm_token": {"validators": []}}


class BroadcastSerializer(serializers.ModelSerializer):
    class Meta:
        model = Broadcast
        fields = [
            "id", "title", "message", "image", "deep_link", "audience", "selected_users", "scheduled_at", "status",
            "recipient_count", "attempt_count", "success_count", "failure_count", "started_at", "finished_at", "created_at",
        ]
        read_only_fields = ["id", "status", "recipient_count", "attempt_count", "success_count", "failure_count", "started_at", "finished_at", "created_at"]

    def validate_image(self, value):
        if value:
            validate_image_upload(value)
        return value

    def validate(self, attrs):
        if attrs.get("audience") == Broadcast.Audience.SELECTED and not attrs.get("selected_users"):
            raise serializers.ValidationError({"selected_users": "Select at least one recipient."})
        return attrs
