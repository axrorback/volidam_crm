from __future__ import annotations

import io
import json
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.addresses.services import create_address
from apps.authentication.sms import InMemorySMSProvider
from apps.catalog.models import Category, Product
from apps.common.geo import make_point
from apps.common.models import SystemSettings
from apps.couriers.services import create_courier, go_online, record_location
from apps.inventory.models import Warehouse
from apps.inventory.services import receive
from apps.notifications.push import InMemoryPushProvider
from apps.telegram_accounts.client import InMemoryTelegramClient
from integrations.click_api.gateways import StubClickGateway

# Tashkent reference points
WAREHOUSE = (41.3111, 69.2797)
HOME = (41.3150, 69.2850)
NEAR_HOME = (41.3160, 69.2860)   # ~140 m from HOME
FAR = (41.3500, 69.3500)         # ~7 km away


@pytest.fixture(autouse=True)
def _clean_providers(settings):
    InMemorySMSProvider.outbox.clear()
    InMemoryPushProvider.sent.clear()
    InMemoryPushProvider.invalid_tokens.clear()
    InMemoryTelegramClient.reset()
    StubClickGateway.reset()
    from django.core.cache import cache

    cache.clear()


@pytest.fixture
def sys_settings(db):
    s = SystemSettings.load()
    s.dispatch_radii_km = [1, 2, 5]
    s.delivery_fee = Decimal("5000")
    s.location_min_interval_seconds = 0
    s.save()
    return SystemSettings.load()


@pytest.fixture
def api():
    return APIClient()


def client_for(user) -> APIClient:
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture
def customer(db):
    return User.objects.create_user(phone="+998901112233", full_name="Ali Valiyev", role=Role.CUSTOMER)


@pytest.fixture
def other_customer(db):
    return User.objects.create_user(phone="+998901112244", full_name="Vali Aliyev", role=Role.CUSTOMER)


@pytest.fixture
def admin_user(db):
    return User.objects.create_user(phone="+998935550000", password="Str0ng-Pass-123", full_name="Admin", role=Role.ADMIN)


@pytest.fixture
def operator_user(db):
    return User.objects.create_user(phone="+998935550001", password="Str0ng-Pass-123", full_name="Operator", role=Role.OPERATOR)


@pytest.fixture
def address(customer):
    return create_address(customer, {"title": "HOME", "full_address": "Toshkent, Amir Temur 1", "latitude": HOME[0], "longitude": HOME[1], "is_default": True})


@pytest.fixture
def category(db):
    return Category.objects.create(name="Katta idishlar", slug="katta")


def make_product(category, volume="19", price="15000", sku=None, discount=None, **kw):
    return Product.objects.create(
        name=f"Suv {volume}L", slug=f"suv-{volume}-{uuid.uuid4().hex[:6]}", category=category, volume_liters=Decimal(volume),
        price=Decimal(price), discount_price=Decimal(discount) if discount else None, sku=sku or uuid.uuid4().hex[:10], **kw,
    )


@pytest.fixture
def warehouse(db):
    return Warehouse.objects.create(name="Markaziy", code="WH1", location=make_point(*WAREHOUSE))


@pytest.fixture
def product(category, warehouse):
    p = make_product(category)
    receive(warehouse, p, 100)
    return p


def make_courier(admin, phone, location=None, online=True, capacity=None):
    profile = create_courier(full_name=f"Kuryer {phone[-4:]}", phone=phone, created_by=admin, vehicle_capacity_liters=capacity)
    if online:
        go_online(profile.user)
        if location:
            record_location(profile.user, latitude=location[0], longitude=location[1], accuracy=5, timestamp=timezone.now())
    return profile.user


@pytest.fixture
def courier(admin_user, sys_settings):
    return make_courier(admin_user, "+998971000001", location=NEAR_HOME)


def add_to_cart(user, product, qty=1):
    from apps.cart.services import add_item

    return add_item(user, product.id, qty)


def checkout(user, address, method="CASH", key=None, **extra):
    c = client_for(user)
    body = {"address_id": str(address.id), "payment_method": method, "address_confirmed": True, **extra}
    return c.post("/api/v1/orders/checkout/", body, format="json", HTTP_IDEMPOTENCY_KEY=key or uuid.uuid4().hex)


def place_order(user, address, product, qty=1, method="CASH"):
    from apps.orders.models import Order

    add_to_cart(user, product, qty)
    resp = checkout(user, address, method)
    assert resp.status_code == 201, resp.content
    return Order.objects.get(pk=resp.json()["data"]["id"])


def jpeg(name="proof.jpg", color=(10, 120, 200)) -> SimpleUploadedFile:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(buf, "JPEG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


def run_outbox():
    from apps.events.relay import publish_pending

    while publish_pending():
        pass


PAYMENT_FIXTURES = Path(__file__).parent / "fixtures" / "payment_click"


def paid_event(payment=None, **overrides) -> dict:
    """The owner's sample payment.click event, addressed to ``payment``."""
    data = json.loads((PAYMENT_FIXTURES / "paid.json").read_text())
    if payment is not None:
        data |= {"order_id": str(uuid.uuid5(payment.pk, "click")), "order_account": payment.external_service_id, "amount_uzs": f"{payment.amount:.0f}"}
    return data | overrides


class FakeMessage:
    def __init__(self, body, offset=0):
        self._value = body if isinstance(body, bytes | None) else json.dumps(body).encode()
        self._offset = offset

    def value(self):
        return self._value

    def topic(self):
        return "payment.click"

    def partition(self):
        return 0

    def offset(self):
        return self._offset

    def error(self):
        return None


def pay_with_click(payment) -> None:
    from apps.payments.click_events import handle_message

    handle_message(FakeMessage(paid_event(payment)))
