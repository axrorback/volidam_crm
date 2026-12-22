from rest_framework import serializers

from .models import User


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "phone", "full_name", "role", "avatar", "is_active", "date_joined", "last_login"]
        read_only_fields = fields


class UserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["full_name", "avatar"]

    def validate_avatar(self, value):
        from apps.common.validators import validate_image_upload

        if value:
            validate_image_upload(value)
        return value
