from rest_framework import serializers

from .models import MAX_ITEM_QUANTITY


class CartItemAddSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_ITEM_QUANTITY, default=1)


class CartItemUpdateSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_ITEM_QUANTITY)


class CartProductQuantitySerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=0, max_value=MAX_ITEM_QUANTITY)


def serialize_summary(summary, request=None) -> dict:
    def img(product):
        if not product.image:
            return None
        return request.build_absolute_uri(product.image.url) if request else product.image.url

    return {
        "items": [
            {
                "id": str(line.item.id),
                "product": {
                    "id": str(line.product.id), "name": line.product.name, "volume_liters": str(line.product.volume_liters),
                    "image": img(line.product), "sku": line.product.sku,
                },
                "quantity": line.item.quantity,
                "unit_price": str(line.unit_price),
                "original_unit_price": str(line.original_unit_price),
                "line_total": str(line.line_total),
                "line_discount": str(line.line_discount),
                "available_quantity": line.available_quantity,
                "issues": line.issues,
            }
            for line in summary.lines
        ],
        "item_count": sum(line.item.quantity for line in summary.lines),
        "subtotal": str(summary.subtotal),
        "discount": str(summary.discount),
        "delivery_fee": str(summary.delivery_fee),
        "total": str(summary.total),
        "currency": summary.currency,
        "total_volume_liters": str(summary.total_volume_liters),
        "is_valid": summary.is_valid,
        "issues": summary.issues,
    }
