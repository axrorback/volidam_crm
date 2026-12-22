from rest_framework import serializers

from apps.common.validators import validate_image_upload

from .models import Category, Product, ProductImage


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description", "image", "sort_order"]


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "image", "alt_text", "sort_order"]


class ProductSerializer(serializers.ModelSerializer):
    category = CategorySerializer(read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    available_quantity = serializers.IntegerField(read_only=True)
    is_available = serializers.SerializerMethodField()
    effective_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    discount_percent = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id", "name", "slug", "description", "category", "volume_liters", "price", "discount_price",
            "effective_price", "discount_percent", "currency", "image", "images", "sku", "is_featured",
            "available_quantity", "is_available",
        ]

    def get_is_available(self, obj) -> bool:
        return getattr(obj, "available_quantity", 0) > 0

    def get_discount_percent(self, obj) -> int | None:
        if obj.discount_price is None or not obj.price:
            return None
        return int(round((1 - obj.discount_price / obj.price) * 100))


class AdminCategorySerializer(serializers.ModelSerializer):
    # Explicit defaults: multipart forms omit unchecked booleans.
    is_active = serializers.BooleanField(default=True)
    product_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description", "image", "sort_order", "is_active", "product_count", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at", "product_count"]

    def validate_image(self, value):
        if value:
            validate_image_upload(value)
        return value


class AdminProductSerializer(serializers.ModelSerializer):
    is_active = serializers.BooleanField(default=True)
    is_featured = serializers.BooleanField(default=False)
    images = ProductImageSerializer(many=True, read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    available_quantity = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Product
        fields = [
            "id", "name", "slug", "description", "category", "category_name", "volume_liters", "weight_kg",
            "price", "discount_price", "currency", "image", "images", "sku", "is_active", "is_featured",
            "sort_order", "available_quantity", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "images", "category_name", "available_quantity"]

    def validate_image(self, value):
        if value:
            validate_image_upload(value)
        return value

    def validate(self, attrs):
        price = attrs.get("price", getattr(self.instance, "price", None))
        discount = attrs.get("discount_price", getattr(self.instance, "discount_price", None))
        if discount is not None and price is not None and discount >= price:
            raise serializers.ValidationError({"discount_price": "Discount price must be lower than price."})
        return attrs


class ProductImageUploadSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "image", "alt_text", "sort_order"]

    def validate_image(self, value):
        validate_image_upload(value)
        return value
