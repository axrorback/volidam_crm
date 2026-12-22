from decimal import Decimal

import pytest

from apps.inventory.services import receive

from .conftest import add_to_cart, client_for, make_product

pytestmark = pytest.mark.django_db


def test_product_listing_filters(api, category, warehouse, product):
    small = make_product(category, volume="5", price="5000")
    receive(warehouse, small, 10)
    make_product(category, volume="10", price="9000", is_active=False)
    no_stock = make_product(category, volume="20", price="16000")
    r = api.get("/api/v1/catalog/products/")
    names = [p["volume_liters"] for p in r.json()["data"]["results"]]
    assert "10.00" not in names and len(names) == 3
    r = api.get("/api/v1/catalog/products/?volume=19")
    assert [p["id"] for p in r.json()["data"]["results"]] == [str(product.id)]
    r = api.get("/api/v1/catalog/products/?in_stock=true")
    ids = {p["id"] for p in r.json()["data"]["results"]}
    assert str(no_stock.id) not in ids and str(small.id) in ids
    r = api.get("/api/v1/catalog/products/?ordering=-price")
    prices = [Decimal(p["price"]) for p in r.json()["data"]["results"]]
    assert prices == sorted(prices, reverse=True)
    r = api.get("/api/v1/catalog/products/?search=5L")
    assert r.json()["data"]["count"] >= 1


def test_categories_and_home(api, product):
    assert len(api.get("/api/v1/catalog/categories/").json()["data"]) == 1
    home = api.get("/api/v1/catalog/home/").json()["data"]
    assert {"banners", "categories", "featured", "popular", "discounts"} <= set(home)


def test_cart_pricing_uses_database_prices(customer, category, warehouse, sys_settings):
    p = make_product(category, price="15000", discount="14000")
    receive(warehouse, p, 50)
    c = client_for(customer)
    r = c.post("/api/v1/cart/items/", {"product_id": str(p.id), "quantity": 3, "price": "1"}, format="json")
    data = r.json()["data"]
    assert data["subtotal"] == "45000.00" and data["discount"] == "3000.00"
    assert data["delivery_fee"] == "5000.00" and data["total"] == "47000.00"
    item_id = data["items"][0]["id"]
    data = c.patch(f"/api/v1/cart/items/{item_id}/", {"quantity": 1}, format="json").json()["data"]
    assert data["total"] == "19000.00"
    p.price = Decimal("20000")
    p.discount_price = None
    p.save()
    assert c.get("/api/v1/cart/").json()["data"]["total"] == "25000.00"
    data = c.delete(f"/api/v1/cart/items/{item_id}/").json()["data"]
    assert data["items"] == []


def test_cart_flags_inactive_and_out_of_stock(customer, product, sys_settings):
    add_to_cart(customer, product, 5)
    c = client_for(customer)
    product.is_active = False
    product.save()
    data = c.get("/api/v1/cart/").json()["data"]
    assert not data["is_valid"] and "PRODUCT_INACTIVE" in data["items"][0]["issues"]
    product.is_active = True
    product.save()
    from apps.inventory.models import Stock

    Stock.objects.update(quantity=2)
    data = c.get("/api/v1/cart/").json()["data"]
    assert "INSUFFICIENT_STOCK" in data["items"][0]["issues"]


def test_cart_requires_customer(courier, product):
    assert client_for(courier).get("/api/v1/cart/").status_code == 403


def test_clear_cart(customer, product, sys_settings):
    add_to_cart(customer, product, 2)
    c = client_for(customer)
    assert c.delete("/api/v1/cart/clear/").json()["data"]["items"] == []


def test_set_product_quantity_is_repeatable(customer, product):
    client = client_for(customer)
    url = f"/api/v1/cart/products/{product.id}/"
    for _ in range(2):
        data = client.put(url, {"quantity": 3}, format="json").json()["data"]
        assert [i["quantity"] for i in data["items"]] == [3]
    for _ in range(2):
        response = client.put(url, {"quantity": 0}, format="json")
        assert response.status_code == 200
        assert response.json()["data"]["items"] == []


def test_set_quantity_rejects_inactive_product(customer, product):
    product.is_active = False
    product.save()
    response = client_for(customer).put(f"/api/v1/cart/products/{product.id}/", {"quantity": 1}, format="json")
    assert response.status_code == 404
