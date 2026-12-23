from rest_framework import serializers

from .models import Address


class AddressSerializer(serializers.ModelSerializer):
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)

    class Meta:
        model = Address
        fields = [
            "id", "title", "label", "full_address", "entrance", "floor", "apartment", "instructions",
            "latitude", "longitude", "gps_accuracy", "is_default", "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class ReverseGeocodeQuerySerializer(serializers.Serializer):
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)
