from rest_framework import serializers

from .models import Rating


class RateOrderSerializer(serializers.Serializer):
    stars = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(max_length=500, required=False, allow_blank=True, allow_null=True, default=None)


class RatingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Rating
        fields = ["stars", "comment", "created_at"]


class AdminRatingSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source="order.order_number", read_only=True)
    customer_name = serializers.CharField(source="customer.full_name", read_only=True)
    courier_name = serializers.CharField(source="courier.full_name", read_only=True)

    class Meta:
        model = Rating
        fields = ["id", "order", "order_number", "customer_name", "courier", "courier_name", "stars", "comment", "created_at"]
