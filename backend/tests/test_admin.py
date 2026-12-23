import pytest

from apps.couriers.models import CourierProfile
from apps.inventory.models import Stock, StockMovement

from .conftest import client_for, jpeg, place_order

pytestmark = pytest.mark.django_db


def test_admin_endpoints_require_admin(customer, courier):
    for user in (customer, courier):
        c = client_for(user)
        assert c.get("/api/v1/admin/orders/").status_code == 403
        assert c.get("/api/v1/admin/products/").status_code == 403


def test_courier_registration_by_admin(admin_user, customer):
    c = client_for(admin_user)
    r = c.post("/api/v1/admin/couriers/", {"full_name": "Yangi Kuryer", "phone": "97 123 45 67"}, format="json")
    assert r.status_code == 201 and r.json()["data"]["phone"] == "+998971234567"
    assert c.post("/api/v1/admin/couriers/", {"full_name": "Xasan", "phone": customer.phone}, format="json").json()["error"]["code"] == "PHONE_IN_USE"
    uid = r.json()["data"]["id"]
    assert c.post(f"/api/v1/admin/couriers/{uid}/revoke/").json()["data"]["is_authorized"] is False
    assert CourierProfile.objects.get(user_id=uid).is_authorized is False


def test_product_and_category_management(admin_user, category):
    c = client_for(admin_user)
    r = c.post("/api/v1/admin/products/", {
        "name": "Suv 10L", "slug": "suv-10l", "category": str(category.id), "volume_liters": "10", "price": "9000",
        "discount_price": "8500", "sku": "W10", "is_featured": True,
    }, format="json")
    assert r.status_code == 201, r.content
    pid = r.json()["data"]["id"]
    assert c.post(f"/api/v1/admin/products/{pid}/images/", {"image": jpeg("p.jpg")}, format="multipart").status_code == 201
    bad = c.patch(f"/api/v1/admin/products/{pid}/", {"discount_price": "10000"}, format="json")
    assert bad.status_code == 400
    assert c.delete(f"/api/v1/admin/products/{pid}/").status_code == 204
    assert c.get(f"/api/v1/admin/products/{pid}/").json()["data"]["is_active"] is False
    r = c.post("/api/v1/admin/categories/", {"name": "Dispenserlar", "slug": "dispenser"}, format="json")
    assert r.status_code == 201


def test_inventory_operations(admin_user, product, warehouse):
    c = client_for(admin_user)
    base = {"warehouse": str(warehouse.id), "product": str(product.id)}
    assert c.post("/api/v1/admin/stocks/operation/", {**base, "operation": "RECEIVE", "quantity": 20}, format="json").status_code == 201
    assert c.post("/api/v1/admin/stocks/operation/", {**base, "operation": "DAMAGE", "quantity": 5, "note": "Singan"}, format="json").status_code == 201
    r = c.post("/api/v1/admin/stocks/operation/", {**base, "operation": "MANUAL_ISSUE", "quantity": 1000}, format="json")
    assert r.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    assert Stock.objects.get().quantity == 115
    assert StockMovement.objects.count() == 3
    assert c.get("/api/v1/admin/stocks/movements/").json()["data"]["count"] == 3
    assert c.post("/api/v1/admin/stocks/operation/", {**base, "operation": "ADJUST", "quantity": 50}, format="json").status_code == 201
    assert Stock.objects.get().quantity == 50


def test_cannot_adjust_below_reserved(admin_user, customer, address, product, warehouse, sys_settings):
    place_order(customer, address, product, qty=10)
    r = client_for(admin_user).post("/api/v1/admin/stocks/operation/", {"warehouse": str(warehouse.id), "product": str(product.id), "operation": "ADJUST", "quantity": 5}, format="json")
    assert r.json()["error"]["code"] == "INSUFFICIENT_STOCK"


def test_admin_order_management(admin_user, customer, address, product, sys_settings):
    order = place_order(customer, address, product)
    c = client_for(admin_user)
    data = c.get(f"/api/v1/admin/orders/?search={order.order_number}").json()["data"]
    assert data["count"] == 1
    detail = c.get(f"/api/v1/admin/orders/{order.id}/").json()["data"]
    assert detail["payments"][0]["method"] == "CASH" and len(detail["history"]) == 3
    assert c.get("/api/v1/admin/orders/?status=READY_FOR_DISPATCH&payment_method=CASH").json()["data"]["count"] == 1
    r = c.post(f"/api/v1/admin/orders/{order.id}/cancel/", {"reason": "Test"}, format="json")
    assert r.json()["data"]["status"] == "CANCELLED"


def test_customer_admin(admin_user, customer, address, product, sys_settings):
    place_order(customer, address, product)
    c = client_for(admin_user)
    data = c.get(f"/api/v1/admin/customers/{customer.id}/").json()["data"]
    assert data["order_count"] == 1 and len(data["addresses"]) == 1
    assert c.post(f"/api/v1/admin/customers/{customer.id}/suspend/").json()["data"]["is_active"] is False
    from apps.accounts.models import User

    assert client_for(User.objects.get(pk=customer.pk)).get("/api/v1/cart/").status_code == 403


def test_settings_update(admin_user):
    c = client_for(admin_user)
    r = c.patch("/api/v1/admin/settings/", {"dispatch_radii_km": [5, 1, 2], "offer_ttl_seconds": 45}, format="json")
    assert r.json()["data"]["dispatch_radii_km"] == [1, 2, 5] and r.json()["data"]["offer_ttl_seconds"] == 45
    assert c.patch("/api/v1/admin/settings/", {"delivery_normal_threshold_m": 500, "delivery_warning_threshold_m": 100}, format="json").status_code == 400


def test_live_map_and_analytics(admin_user, customer, address, product, courier, sys_settings):
    from apps.dispatch.engine import run_dispatch
    from apps.dispatch.services import accept_offer
    from apps.payments.services import confirm_cash_collection

    order = place_order(customer, address, product, qty=2)
    accept_offer(run_dispatch(order.id)[0].id, courier)
    cc = client_for(courier)
    cc.post(f"/api/v1/courier/orders/{order.id}/pickup/")
    cc.post(f"/api/v1/courier/orders/{order.id}/start/")
    confirm_cash_collection(order.id, courier, order.total_amount)
    c = client_for(admin_user)
    live = c.get("/api/v1/admin/live/").json()["data"]
    assert live["couriers"][0]["courier_id"] == str(courier.pk) and live["couriers"][0]["availability"] == "BUSY"
    ov = c.get("/api/v1/admin/analytics/overview/?preset=today").json()["data"]
    assert ov["cash_revenue"] == "35000.00" and ov["click_revenue"] == "0" and ov["online_couriers"] == 1
    sales = c.get("/api/v1/admin/analytics/sales/?preset=7d").json()["data"]
    assert sales["total_revenue"] == "35000.00" and sales["order_count"] == 1
    csv = c.get("/api/v1/admin/analytics/sales/?preset=7d&export=csv")
    assert csv["Content-Type"].startswith("text/csv") and b"revenue" in csv.content
    xlsx = c.get("/api/v1/admin/analytics/couriers/?preset=30d&export=xlsx")
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"
    for report in ("couriers", "customers", "inventory"):
        assert c.get(f"/api/v1/admin/analytics/{report}/?preset=custom&date_from=2026-01-01&date_to=2026-12-31").status_code == 200
    stats = cc.get("/api/v1/courier/statistics/").json()["data"]
    assert stats["offers_accepted"] == 1


def test_advertisements(admin_user, api, courier):
    from django.utils import timezone

    c = client_for(admin_user)
    now = timezone.now()
    r = c.post("/api/v1/admin/advertisements/", {
        "title": "Yozgi aksiya", "image": jpeg("ad.jpg"), "starts_at": (now - timezone.timedelta(days=1)).isoformat(),
        "ends_at": (now + timezone.timedelta(days=1)).isoformat(), "audience": "ALL_CUSTOMERS", "target_type": "SCREEN", "target_value": "catalog",
    }, format="multipart")
    assert r.status_code == 201, r.content
    assert len(api.get("/api/v1/catalog/banners/").json()["data"]) == 1
    assert client_for(courier).get("/api/v1/courier/banners/").json()["data"] == []


def test_openapi_schema(api):
    r = api.get("/api/schema/?format=json")
    assert r.status_code == 200
