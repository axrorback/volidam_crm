from rest_framework import serializers

from .models import Stock, StockMovement, Warehouse


class WarehouseSerializer(serializers.ModelSerializer):
    latitude = serializers.FloatField(source="location.y", min_value=-90, max_value=90)
    longitude = serializers.FloatField(source="location.x", min_value=-180, max_value=180)

    class Meta:
        model = Warehouse
        fields = ["id", "name", "code", "address", "latitude", "longitude", "phone", "is_active", "requires_pickup", "created_at"]
        read_only_fields = ["id", "created_at"]

    def _point(self, validated):
        from apps.common.geo import make_point

        loc = validated.pop("location", None)
        if loc:
            current = getattr(self.instance, "location", None)
            lat = loc.get("y", current.y if current else None)
            lng = loc.get("x", current.x if current else None)
            validated["location"] = make_point(lat, lng)
        return validated

    def create(self, validated_data):
        return super().create(self._point(validated_data))

    def update(self, instance, validated_data):
        return super().update(instance, self._point(validated_data))


class StockSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    available = serializers.IntegerField(read_only=True)
    is_low = serializers.SerializerMethodField()

    class Meta:
        model = Stock
        fields = [
            "id", "warehouse", "warehouse_name", "product", "product_name", "product_sku", "quantity",
            "reserved", "available", "low_stock_threshold", "is_low", "updated_at",
        ]
        read_only_fields = ["id", "quantity", "reserved", "updated_at"]

    def get_is_low(self, obj) -> bool:
        threshold = obj.low_stock_threshold
        if threshold is None:
            threshold = self.context.get("default_threshold", 20)
        return obj.available <= threshold


class StockMovementSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="stock.product.name", read_only=True)
    warehouse_name = serializers.CharField(source="stock.warehouse.name", read_only=True)
    order_number = serializers.CharField(source="order.order_number", default=None, read_only=True)
    actor_name = serializers.CharField(source="actor.full_name", default=None, read_only=True)

    class Meta:
        model = StockMovement
        fields = [
            "id", "stock", "product_name", "warehouse_name", "movement_type", "quantity_delta", "reserved_delta",
            "quantity_after", "reserved_after", "order", "order_number", "actor_name", "note", "created_at",
        ]


class StockOperationSerializer(serializers.Serializer):
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.all())
    product = serializers.PrimaryKeyRelatedField(queryset=__import__("apps.catalog.models", fromlist=["Product"]).Product.objects.all())
    operation = serializers.ChoiceField(choices=["RECEIVE", "ADJUST", "DAMAGE", "MANUAL_ISSUE", "RETURN"])
    quantity = serializers.IntegerField(min_value=0)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
