from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import UUIDModel

MAX_ITEM_QUANTITY = 100


class Cart(UUIDModel):
    user = models.OneToOneField("accounts.User", on_delete=models.CASCADE, related_name="cart")


class CartItem(UUIDModel):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("catalog.Product", on_delete=models.CASCADE, related_name="+")
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(MAX_ITEM_QUANTITY)])

    class Meta:
        ordering = ["created_at"]
        constraints = [models.UniqueConstraint(fields=["cart", "product"], name="uniq_cart_product")]
