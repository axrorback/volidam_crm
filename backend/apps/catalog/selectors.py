from django.db.models import IntegerField, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce

from .models import Product


def products_with_availability(queryset=None):
    """Annotate ``available_quantity`` (sum over active warehouses) without N+1 queries."""
    from apps.inventory.models import Stock

    qs = queryset if queryset is not None else Product.objects.all()
    available = (
        Stock.objects.filter(product=OuterRef("pk"), warehouse__is_active=True)
        .values("product")
        .annotate(total=Sum("quantity") - Sum("reserved"))
        .values("total")
    )
    return qs.select_related("category").prefetch_related("images").annotate(
        available_quantity=Coalesce(Subquery(available, output_field=IntegerField()), Value(0))
    )


def customer_products():
    return products_with_availability(Product.objects.purchasable())


def recently_purchased(user, limit: int = 10):
    from apps.orders.models import OrderItem

    product_ids = (
        OrderItem.objects.filter(order__customer=user, product__isnull=False)
        .order_by("-order__created_at")
        .values_list("product_id", flat=True)
    )
    seen: list = []
    for pid in product_ids[:100]:
        if pid not in seen:
            seen.append(pid)
        if len(seen) >= limit:
            break
    products = {p.id: p for p in customer_products().filter(id__in=seen)}
    return [products[p] for p in seen if p in products]


def popular_products(limit: int = 10):
    from apps.orders.models import OrderItem, OrderStatus

    popular = (
        OrderItem.objects.filter(order__status=OrderStatus.DELIVERED, product=OuterRef("pk"))
        .values("product")
        .annotate(qty=Sum("quantity"))
        .values("qty")
    )
    return (
        customer_products()
        .annotate(sold=Coalesce(Subquery(popular, output_field=IntegerField()), Value(0)))
        .order_by("-sold", "sort_order")[:limit]
    )
