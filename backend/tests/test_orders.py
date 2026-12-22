import re
import uuid

import pytest

from apps.inventory.models import Stock, StockMovement
from apps.orders.models import Order, OrderStatus, OrderStatusHistory
from apps.orders.services import transition
from apps.orders.state_machine import InvalidTransition

from .conftest import add_to_cart, checkout, client_for, place_order

pytestmark = pytest.mark.django_db


def test_cash_checkout(customer, address, product, sys_settings):
    add_to_cart(customer, product, 3)
    r = checkout(customer, address, "CASH", current_latitude=41.3151, current_longitude=69.2851)
    assert r.status_code == 201, r.content
    data = r.json()["data"]
    assert re.match(r"^VLDM-\d{2}-\d{3,}$", data["order_number"])
    assert data["total_amount"] == "50000.00"  # 3 x 15000 + 5000 delivery
    assert data["status"] == OrderStatus.READY_FOR_DISPATCH
    order = Order.objects.get(pk=data["id"])
    assert order.payment_status == "UNPAID"
    stock = Stock.objects.get(product=product)
    assert (stock.quantity, stock.reserved) == (100, 3)
    assert customer.cart.items.count() == 0
    assert list(order.history.values_list("new_status", flat=True)) == ["PENDING_PAYMENT", "CONFIRMED", "READY_FOR_DISPATCH"]
    assert order.checkout_distance_m is not None and order.checkout_distance_m < 50


def test_order_numbers_are_sequential(customer, address, product, sys_settings):
    a = place_order(customer, address, product)
    b = place_order(customer, address, product)
    assert int(b.order_number.rsplit("-", 1)[1]) == int(a.order_number.rsplit("-", 1)[1]) + 1


def test_duplicate_checkout_is_idempotent(customer, address, product, sys_settings):
    add_to_cart(customer, product, 1)
    key = uuid.uuid4().hex
    r1 = checkout(customer, address, key=key)
    r2 = checkout(customer, address, key=key)
    assert r1.status_code == r2.status_code == 201
    assert r1.json()["data"]["id"] == r2.json()["data"]["id"]
    assert Order.objects.count() == 1


def test_checkout_requires_idempotency_key_and_confirmation(customer, address, product, sys_settings):
    add_to_cart(customer, product, 1)
    c = client_for(customer)
    r = c.post("/api/v1/orders/checkout/", {"address_id": str(address.id), "payment_method": "CASH", "address_confirmed": True}, format="json")
    assert r.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"
    r = checkout(customer, address, address_confirmed=False)
    assert r.json()["error"]["code"] == "ADDRESS_NOT_CONFIRMED"


def test_stock_change_before_checkout(customer, address, product, sys_settings):
    add_to_cart(customer, product, 5)
    Stock.objects.filter(product=product).update(quantity=3)
    r = checkout(customer, address)
    assert r.status_code == 409 and r.json()["error"]["code"] == "CART_INVALID"
    assert Order.objects.count() == 0


def test_inactive_product_in_cart_blocks_checkout(customer, address, product, sys_settings):
    add_to_cart(customer, product, 1)
    product.is_active = False
    product.save()
    assert checkout(customer, address).json()["error"]["code"] == "CART_INVALID"


def test_address_snapshot_is_immutable(customer, address, product, sys_settings):
    order = place_order(customer, address, product)
    c = client_for(customer)
    c.patch(f"/api/v1/addresses/{address.id}/", {"full_address": "Yangi manzil", "latitude": 40.0, "longitude": 70.0}, format="json")
    order.refresh_from_db()
    assert order.delivery_address["full_address"] == "Toshkent, Amir Temur 1"
    assert round(order.delivery_location.y, 3) == 41.315


def test_customer_cancel_releases_stock(customer, address, product, sys_settings):
    order = place_order(customer, address, product, qty=2)
    r = client_for(customer).post(f"/api/v1/orders/{order.id}/cancel/", {"reason": "Fikrim o'zgardi"}, format="json")
    assert r.json()["data"]["status"] == "CANCELLED"
    assert Stock.objects.get(product=product).reserved == 0
    assert StockMovement.objects.filter(order=order, movement_type="RELEASE").exists()
    order.refresh_from_db()
    assert order.payment_status == "CANCELLED"


def test_other_customer_cannot_see_or_cancel(customer, other_customer, address, product, sys_settings):
    order = place_order(customer, address, product)
    c = client_for(other_customer)
    assert c.get(f"/api/v1/orders/{order.id}/").status_code == 404
    assert c.post(f"/api/v1/orders/{order.id}/cancel/", {}, format="json").status_code == 404
    assert c.get(f"/api/v1/orders/{order.id}/tracking/").status_code == 404


def test_state_machine_rejects_invalid_transitions(customer, address, product, sys_settings):
    order = place_order(customer, address, product)
    with pytest.raises(InvalidTransition):
        transition(order, OrderStatus.DELIVERED)
    order.status = OrderStatus.DELIVERED
    with pytest.raises(InvalidTransition):
        transition(order, OrderStatus.PREPARING)
    order.status = OrderStatus.CANCELLED
    with pytest.raises(InvalidTransition):
        transition(order, OrderStatus.ACCEPTED)


def test_tracking_endpoint(customer, address, product, sys_settings):
    order = place_order(customer, address, product)
    data = client_for(customer).get(f"/api/v1/orders/{order.id}/tracking/").json()["data"]
    assert data["status"] == "READY_FOR_DISPATCH" and data["courier"] is None
    assert OrderStatusHistory.objects.filter(order=order).count() == 3


def test_order_list(customer, address, product, sys_settings):
    place_order(customer, address, product)
    data = client_for(customer).get("/api/v1/orders/").json()["data"]
    assert data["count"] == 1 and data["results"][0]["item_count"] == 1
