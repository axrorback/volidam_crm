"""Cart pricing. Prices always come from the database, never from the client."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction

from apps.catalog.models import Product
from apps.catalog.selectors import products_with_availability
from apps.common.exceptions import NotFound, ServiceError
from apps.common.models import SystemSettings

from .models import MAX_ITEM_QUANTITY, Cart, CartItem


def get_cart(user) -> Cart:
    cart, _ = Cart.objects.get_or_create(user=user)
    return cart


@dataclass
class PricedLine:
    item: CartItem
    product: Product
    unit_price: Decimal
    original_unit_price: Decimal
    line_total: Decimal
    line_discount: Decimal
    available_quantity: int
    issues: list[str] = field(default_factory=list)


@dataclass
class CartSummary:
    lines: list[PricedLine]
    subtotal: Decimal
    discount: Decimal
    delivery_fee: Decimal
    total: Decimal
    currency: str
    is_valid: bool
    total_volume_liters: Decimal
    issues: list[str]


def price_cart(cart: Cart) -> CartSummary:
    settings_obj = SystemSettings.load()
    items = list(cart.items.select_related("product"))
    products = {p.id: p for p in products_with_availability().filter(id__in=[i.product_id for i in items])}
    lines: list[PricedLine] = []
    subtotal = discount = Decimal("0")
    volume = Decimal("0")
    issues: list[str] = []
    for item in items:
        product = products[item.product_id]
        original = product.price
        unit = product.effective_price
        line_issues = []
        if not product.is_active or not product.category.is_active:
            line_issues.append("PRODUCT_INACTIVE")
        if product.available_quantity < item.quantity:
            line_issues.append("INSUFFICIENT_STOCK")
        line_total = unit * item.quantity
        line_discount = (original - unit) * item.quantity
        if not line_issues:
            subtotal += original * item.quantity
            discount += line_discount
            volume += product.volume_liters * item.quantity
        issues.extend(f"{product.id}:{code}" for code in line_issues)
        lines.append(PricedLine(item, product, unit, original, line_total, line_discount, product.available_quantity, line_issues))
    after_discount = subtotal - discount
    fee = settings_obj.delivery_fee if after_discount > 0 else Decimal("0")
    if settings_obj.free_delivery_threshold and after_discount >= settings_obj.free_delivery_threshold:
        fee = Decimal("0")
    if items and after_discount < settings_obj.min_order_amount:
        issues.append("MIN_ORDER_AMOUNT")
    return CartSummary(
        lines=lines, subtotal=subtotal, discount=discount, delivery_fee=fee, total=after_discount + fee,
        currency=settings_obj.currency, is_valid=bool(items) and not issues, total_volume_liters=volume, issues=issues,
    )


@transaction.atomic
def add_item(user, product_id, quantity: int) -> CartItem:
    product = Product.objects.purchasable().filter(id=product_id).first()
    if product is None:
        raise NotFound("Product is not available.", "PRODUCT_UNAVAILABLE")
    cart = Cart.objects.select_for_update().get(pk=get_cart(user).pk)
    item, created = CartItem.objects.get_or_create(cart=cart, product=product, defaults={"quantity": quantity})
    if not created:
        item.quantity += quantity
    if item.quantity > MAX_ITEM_QUANTITY:
        raise ServiceError(f"Maximum {MAX_ITEM_QUANTITY} units per product.", "QUANTITY_LIMIT")
    item.save()
    return item


def update_item(user, item_id, quantity: int) -> CartItem:
    item = CartItem.objects.filter(id=item_id, cart__user=user).first()
    if item is None:
        raise NotFound("Cart item not found.")
    item.quantity = quantity
    item.save(update_fields=["quantity", "updated_at"])
    return item


@transaction.atomic
def set_product_quantity(user, product_id, quantity: int) -> None:
    """Make the cart hold exactly ``quantity`` units. Safe to repeat; 0 removes the product."""
    cart = Cart.objects.select_for_update().get(pk=get_cart(user).pk)
    if quantity == 0:
        CartItem.objects.filter(cart=cart, product_id=product_id).delete()
        return
    if not Product.objects.purchasable().filter(id=product_id).exists():
        raise NotFound("Product is not available.", "PRODUCT_UNAVAILABLE")
    CartItem.objects.update_or_create(cart=cart, product_id=product_id, defaults={"quantity": quantity})


def remove_item(user, item_id) -> None:
    deleted, _ = CartItem.objects.filter(id=item_id, cart__user=user).delete()
    if not deleted:
        raise NotFound("Cart item not found.")


def clear(user) -> None:
    CartItem.objects.filter(cart__user=user).delete()
