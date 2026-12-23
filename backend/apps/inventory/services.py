"""Inventory operations. Every change goes through ``_apply`` which locks the
stock row, enforces non-negative invariants and writes a StockMovement."""

from __future__ import annotations

from collections import defaultdict

from django.contrib.gis.db.models.functions import Distance
from django.db import transaction

from apps.common.exceptions import ServiceError
from apps.common.models import SystemSettings
from apps.events.outbox import emit_event

from .models import Stock, StockMovement, Warehouse


class InsufficientStock(ServiceError):
    code = "INSUFFICIENT_STOCK"
    message = "Not enough stock to fulfil the order."
    status_code = 409


def _apply(stock: Stock, movement_type: str, *, qty: int = 0, reserved: int = 0, order=None, actor=None, note: str = "") -> StockMovement:
    new_qty = stock.quantity + qty
    new_reserved = stock.reserved + reserved
    if new_qty < 0 or new_reserved < 0 or new_reserved > new_qty:
        raise InsufficientStock(details={"product_id": str(stock.product_id), "warehouse_id": str(stock.warehouse_id)})
    stock.quantity, stock.reserved = new_qty, new_reserved
    stock.save(update_fields=["quantity", "reserved", "updated_at"])
    movement = StockMovement.objects.create(
        stock=stock, movement_type=movement_type, quantity_delta=qty, reserved_delta=reserved,
        quantity_after=new_qty, reserved_after=new_reserved, order=order, actor=actor, note=note[:255],
    )
    emit_event(
        "inventory.changed", aggregate_type="stock", aggregate_id=stock.id,
        payload={
            "stock_id": str(stock.id), "warehouse_id": str(stock.warehouse_id), "product_id": str(stock.product_id),
            "movement": movement_type, "quantity": new_qty, "reserved": new_reserved,
        },
    )
    threshold = stock.low_stock_threshold if stock.low_stock_threshold is not None else SystemSettings.load().default_low_stock_threshold
    if qty < 0 or reserved > 0:
        if stock.available <= threshold:
            transaction.on_commit(lambda sid=stock.id: _low_stock_alert(sid))
    return movement


def _low_stock_alert(stock_id) -> None:
    from apps.notifications.services import notify_admins

    stock = Stock.objects.select_related("product", "warehouse").get(pk=stock_id)
    notify_admins(
        "Kam qoldiq", f"{stock.product.name}: {stock.warehouse.name} omborida {stock.available} dona qoldi.",
        type_="inventory.low_stock", data={"stock_id": str(stock.id)}, dedupe_key=f"lowstock:{stock.id}", dedupe_seconds=3600,
    )


def _locked_stock(warehouse, product) -> Stock:
    stock, _ = Stock.objects.get_or_create(warehouse=warehouse, product=product)
    return Stock.objects.select_for_update().get(pk=stock.pk)


@transaction.atomic
def receive(warehouse, product, quantity: int, actor=None, note: str = "") -> StockMovement:
    if quantity <= 0:
        raise ServiceError("Quantity must be positive.", "INVALID_QUANTITY")
    return _apply(_locked_stock(warehouse, product), StockMovement.Type.RECEIVE, qty=quantity, actor=actor, note=note)


@transaction.atomic
def write_off(warehouse, product, quantity: int, movement_type: str, actor=None, note: str = "") -> StockMovement:
    if quantity <= 0:
        raise ServiceError("Quantity must be positive.", "INVALID_QUANTITY")
    if movement_type not in (StockMovement.Type.DAMAGE, StockMovement.Type.MANUAL_ISSUE):
        raise ServiceError("Invalid movement type.", "INVALID_MOVEMENT")
    return _apply(_locked_stock(warehouse, product), movement_type, qty=-quantity, actor=actor, note=note)


@transaction.atomic
def adjust(warehouse, product, new_quantity: int, actor=None, note: str = "") -> StockMovement:
    if new_quantity < 0:
        raise ServiceError("Quantity cannot be negative.", "INVALID_QUANTITY")
    stock = _locked_stock(warehouse, product)
    return _apply(stock, StockMovement.Type.ADJUST, qty=new_quantity - stock.quantity, actor=actor, note=note or "Stock count")


@transaction.atomic
def return_stock(warehouse, product, quantity: int, actor=None, order=None, note: str = "") -> StockMovement:
    if quantity <= 0:
        raise ServiceError("Quantity must be positive.", "INVALID_QUANTITY")
    return _apply(_locked_stock(warehouse, product), StockMovement.Type.RETURN, qty=quantity, actor=actor, order=order, note=note)


def _required(items) -> dict:
    need: dict = defaultdict(int)
    for item in items:
        need[item.product_id] += item.quantity
    return need


def choose_warehouse(items, delivery_point) -> Warehouse:
    """Nearest active warehouse that can fulfil every line of the order."""
    need = _required(items)
    warehouses = Warehouse.objects.filter(is_active=True).annotate(d=Distance("location", delivery_point)).order_by("d")
    for wh in warehouses:
        stocks = {s.product_id: s.available for s in Stock.objects.filter(warehouse=wh, product_id__in=need.keys())}
        if all(stocks.get(pid, 0) >= q for pid, q in need.items()):
            return wh
    shortages = []
    for pid, q in need.items():
        total = sum(s.available for s in Stock.objects.filter(product_id=pid, warehouse__is_active=True))
        if total < q:
            shortages.append({"product_id": str(pid), "requested": q, "available": max(total, 0)})
    raise InsufficientStock(
        "Some products are out of stock or not available from a single warehouse.",
        details={"shortages": shortages},
    )


def reserve_for_order(order) -> None:
    """Reserve every order line in ``order.warehouse``. Must run inside a transaction."""
    need = _required(order.items.all())
    for pid in sorted(need, key=str):  # deterministic lock order prevents deadlocks
        stock = Stock.objects.select_for_update().filter(warehouse=order.warehouse, product_id=pid).first()
        if stock is None:
            raise InsufficientStock(details={"product_id": str(pid)})
        _apply(stock, StockMovement.Type.RESERVE, reserved=need[pid], order=order, note=order.order_number)


def release_for_order(order, actor=None) -> None:
    """Release reservations of an order that never left the warehouse."""
    _for_each_reserved(order, lambda stock, q: _apply(stock, StockMovement.Type.RELEASE, reserved=-q, order=order, actor=actor, note=order.order_number))


def issue_for_order(order, actor=None) -> None:
    """Goods physically leave the warehouse with the courier."""
    _for_each_reserved(order, lambda stock, q: _apply(stock, StockMovement.Type.ISSUE, qty=-q, reserved=-q, order=order, actor=actor, note=order.order_number))


def return_for_order(order, actor=None) -> None:
    need = _required(order.items.all())
    for pid in sorted(need, key=str):
        stock = Stock.objects.select_for_update().get(warehouse=order.warehouse, product_id=pid)
        _apply(stock, StockMovement.Type.RETURN, qty=need[pid], order=order, actor=actor, note=f"Returned {order.order_number}")


def _for_each_reserved(order, fn) -> None:
    if order.warehouse_id is None:
        return
    # Only act on what is still reserved for this order (idempotent).
    net: dict = defaultdict(int)
    for m in StockMovement.objects.filter(order=order).values("stock_id", "reserved_delta"):
        net[m["stock_id"]] += m["reserved_delta"]
    for stock_id in sorted((k for k, v in net.items() if v > 0), key=str):
        stock = Stock.objects.select_for_update().get(pk=stock_id)
        fn(stock, net[stock_id])
