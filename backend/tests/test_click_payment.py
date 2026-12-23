"""Creating payments through the external Click API adapter."""

from datetime import timedelta
from decimal import Decimal

import pytest
import requests
from django.utils import timezone

from apps.orders.models import Order, OrderStatus
from apps.payments.models import PaymentEvent
from integrations.click_api import GatewayError, GatewayNotConfigured, GatewayUnavailable, PaymentRequest
from integrations.click_api.gateways import HttpClickGateway, StubClickGateway

from .conftest import add_to_cart, checkout, client_for, pay_with_click, place_order

pytestmark = pytest.mark.django_db
URL = "/api/v1/payments/click/initialize/"


@pytest.fixture
def click_order(customer, address, product, sys_settings):
    return place_order(customer, address, product, qty=2, method="CLICK")


def test_payload_has_exactly_the_agreed_fields():
    payload = PaymentRequest(Decimal("1000.00"), "https://axror.tech/", "Shohijahon").as_payload()
    assert payload == {"amount": 1000, "return_url": "https://axror.tech/", "external_service_id": "Shohijahon"}


def test_checkout_creates_payment_and_stores_the_response(click_order):
    payment = click_order.payments.get()
    assert click_order.status == OrderStatus.PENDING_PAYMENT and payment.status == "PENDING"
    request = StubClickGateway.requests[0]
    assert request.amount == payment.amount == Decimal("35000") and request.external_service_id == str(click_order.pk)
    assert payment.payment_url == payment.provider_response["payment_link"] and payment.provider_order_id is None


def test_reopening_the_payment_reuses_the_same_url(click_order, customer):
    urls = {client_for(customer).post(URL, {"order_id": str(click_order.id)}, format="json").json()["data"]["payment_url"] for _ in range(3)}
    assert urls == {click_order.payments.get().payment_url} and len(StubClickGateway.requests) == 1


def test_gateway_failure_keeps_the_order_and_allows_retry(customer, address, product, sys_settings):
    StubClickGateway.fail_next = True
    add_to_cart(customer, product)
    data = checkout(customer, address, "CLICK").json()["data"]
    assert data["status"] == "PENDING_PAYMENT" and data["click"] == {"error": "CLICK_UNAVAILABLE"}
    assert PaymentEvent.objects.filter(event="click.create_failed").exists()
    r = client_for(customer).post(URL, {"order_id": data["id"]}, format="json")
    assert r.status_code == 200 and r.json()["data"]["payment_url"]


def test_click_is_hidden_and_refused_until_the_contract_is_configured(customer, address, product, sys_settings, settings, api):
    assert api.get("/api/v1/config/").json()["data"]["payment_methods"] == ["CASH", "CLICK"]
    settings.CLICK_GATEWAY = "integrations.click_api.gateways.UnconfiguredClickGateway"
    assert api.get("/api/v1/config/").json()["data"]["payment_methods"] == ["CASH"]
    add_to_cart(customer, product)
    r = checkout(customer, address, "CLICK")
    assert r.status_code == 503 and r.json()["error"]["code"] == "CLICK_NOT_CONFIGURED"
    assert not Order.objects.exists()


def test_other_customer_cannot_pay_or_see_the_order(click_order, other_customer):
    assert client_for(other_customer).post(URL, {"order_id": str(click_order.id)}, format="json").status_code == 404


def test_unpaid_orders_expire_and_release_stock(click_order):
    from apps.inventory.models import Stock
    from apps.orders.tasks import expire_unpaid_orders

    Order.objects.filter(pk=click_order.pk).update(created_at=timezone.now() - timedelta(hours=1))
    assert expire_unpaid_orders() == 1
    click_order.refresh_from_db()
    assert click_order.status == OrderStatus.CANCELLED and Stock.objects.get().reserved == 0


def test_cancelling_a_paid_order_waits_for_a_manual_refund(click_order, customer, admin_user):
    payment = click_order.payments.get()
    pay_with_click(payment)
    client_for(customer).post(f"/api/v1/orders/{click_order.id}/cancel/", {}, format="json")
    payment.refresh_from_db()
    assert payment.status == "REFUND_PENDING"
    refund = f"/api/v1/payments/{payment.id}/refund/"
    assert client_for(customer).post(refund, {}, format="json").status_code == 403
    r = client_for(admin_user).post(refund, {"manual": True, "reason": "test"}, format="json")
    assert r.json()["data"]["status"] == "REFUNDED"


# --- the owner's API over HTTP -------------------------------------------------

REQUEST = PaymentRequest(Decimal("35000.00"), "https://t.me/volidam_bot", "0b9d1a52-0000-4000-8000-000000000001")
LINK = "https://my.click.uz/services/pay?service_id=1&amount=35000"


class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code, self.body = status_code, body

    def json(self):
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


@pytest.fixture
def http(settings, monkeypatch):
    settings.CLICK_API_CREATE_URL = "https://pay.example.uz/api/orders/create/"
    calls = []

    def answer(result):
        def post(url, **kwargs):
            calls.append((url, kwargs))
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr("integrations.click_api.gateways.requests.post", post)
        return calls

    return answer


def test_http_gateway_sends_the_contract_and_reads_the_link(http):
    calls = http(FakeResponse(201, {"success": True, "payment_link": LINK}))
    assert HttpClickGateway().create_payment(REQUEST).payment_url == LINK
    [(url, kwargs)] = calls
    assert url == "https://pay.example.uz/api/orders/create/"
    assert kwargs["json"] == {"amount": 35000, "return_url": "https://t.me/volidam_bot", "external_service_id": REQUEST.external_service_id}
    assert "headers" not in kwargs and kwargs["timeout"]


@pytest.mark.parametrize(("result", "error"), [
    (requests.ConnectionError(), GatewayUnavailable), (requests.Timeout(), GatewayUnavailable), (FakeResponse(502, {}), GatewayUnavailable),
    (FakeResponse(400, {"amount": ["invalid"]}), GatewayError), (FakeResponse(201, ValueError()), GatewayError), (FakeResponse(201, []), GatewayError),
    (FakeResponse(201, {"success": True, "payment_link": None}), GatewayError), (FakeResponse(201, {"success": False, "payment_link": LINK}), GatewayError),
    (FakeResponse(201, {"success": True, "payment_link": "javascript:alert(1)"}), GatewayError),
])
def test_http_gateway_failures_become_gateway_errors(http, result, error):
    http(result)
    with pytest.raises(error):
        HttpClickGateway().create_payment(REQUEST)


def test_http_gateway_without_a_url_hides_click(settings, api):
    settings.CLICK_GATEWAY = "integrations.click_api.gateways.HttpClickGateway"
    assert api.get("/api/v1/config/").json()["data"]["payment_methods"] == ["CASH"]
    with pytest.raises(GatewayNotConfigured):
        HttpClickGateway().create_payment(REQUEST)
