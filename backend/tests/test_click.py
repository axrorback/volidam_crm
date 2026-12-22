import hashlib

import pytest
from django.utils import timezone

from apps.orders.models import Order, OrderStatus
from apps.payments.models import ClickTransaction, Payment, PaymentEvent

from .conftest import client_for, place_order

pytestmark = pytest.mark.django_db
SECRET = "click-test-secret"


def _sign(p, complete=False):
    mp = str(p.get("merchant_prepare_id", "")) if complete else ""
    raw = f"{p['click_trans_id']}{p['service_id']}{SECRET}{p['merchant_trans_id']}{mp}{p['amount']}{p['action']}{p['sign_time']}"
    return hashlib.md5(raw.encode()).hexdigest()


def _params(payment, action=0, trans_id=777001, amount=None, **extra):
    p = {
        "click_trans_id": str(trans_id), "service_id": "1001", "click_paydoc_id": "555001",
        "merchant_trans_id": payment.merchant_trans_id, "amount": amount or f"{payment.amount:.2f}", "action": str(action),
        "error": "0", "error_note": "Success", "sign_time": timezone.now().strftime("%Y-%m-%d %H:%M:%S"), **extra,
    }
    p["sign_string"] = _sign(p, complete=action == 1)
    return p


def _prepare(api, payment, **kw):
    return api.post("/api/v1/payments/click/prepare/", _params(payment, 0, **kw)).json()


def _complete(api, payment, prepare_id, **kw):
    return api.post("/api/v1/payments/click/complete/", _params(payment, 1, merchant_prepare_id=str(prepare_id), **kw)).json()


@pytest.fixture
def click_order(customer, address, product, sys_settings):
    order = place_order(customer, address, product, qty=2, method="CLICK")
    return order, Payment.objects.get(order=order)


def test_click_order_waits_for_payment_and_returns_url(click_order, customer):
    order, payment = click_order
    assert order.status == OrderStatus.PENDING_PAYMENT
    r = client_for(customer).post("/api/v1/payments/click/initialize/", {"order_id": str(order.id)}, format="json")
    url = r.json()["data"]["payment_url"]
    assert url.startswith("https://my.click.uz/services/pay?") and f"transaction_param={payment.merchant_trans_id}" in url
    assert "service_id=1001" in url and "merchant_id=2002" in url and "amount=35000.00" in url


def test_successful_click_flow(api, click_order):
    order, payment = click_order
    prep = _prepare(api, payment)
    assert prep["error"] == 0 and prep["merchant_prepare_id"]
    done = _complete(api, payment, prep["merchant_prepare_id"])
    assert done["error"] == 0 and done["merchant_confirm_id"] == prep["merchant_prepare_id"]
    payment.refresh_from_db()
    order.refresh_from_db()
    assert payment.status == "PAID" and order.payment_status == "PAID"
    assert order.status == OrderStatus.READY_FOR_DISPATCH


def test_duplicate_complete_never_credits_twice(api, click_order):
    order, payment = click_order
    prep = _prepare(api, payment)
    assert _complete(api, payment, prep["merchant_prepare_id"])["error"] == 0
    assert _complete(api, payment, prep["merchant_prepare_id"])["error"] == -4
    assert PaymentEvent.objects.filter(payment=payment, event="click.paid").count() == 1
    assert ClickTransaction.objects.filter(state="CONFIRMED").count() == 1


def test_prepare_is_idempotent(api, click_order):
    _, payment = click_order
    a, b = _prepare(api, payment), _prepare(api, payment)
    assert a["merchant_prepare_id"] == b["merchant_prepare_id"]
    assert ClickTransaction.objects.count() == 1


def test_bad_signature(api, click_order):
    _, payment = click_order
    p = _params(payment)
    p["sign_string"] = "0" * 32
    assert api.post("/api/v1/payments/click/prepare/", p).json()["error"] == -1


def test_wrong_amount_and_unknown_order(api, click_order):
    _, payment = click_order
    assert _prepare(api, payment, amount="1.00")["error"] == -2
    p = _params(payment, merchant_trans_id="nope")
    p["merchant_trans_id"] = "nope"
    p["sign_string"] = _sign(p)
    assert api.post("/api/v1/payments/click/prepare/", p).json()["error"] == -5


def test_missing_params_and_unknown_prepare(api, click_order):
    _, payment = click_order
    assert api.post("/api/v1/payments/click/prepare/", {"click_trans_id": "1"}).json()["error"] == -8
    assert _complete(api, payment, 999999)["error"] == -6


def test_click_reports_failure(api, click_order):
    order, payment = click_order
    prep = _prepare(api, payment)
    res = _complete(api, payment, prep["merchant_prepare_id"], error="-5017", error_note="Insufficient funds")
    assert res["error"] == -9
    payment.refresh_from_db()
    order.refresh_from_db()
    assert payment.status == "FAILED" and order.status == OrderStatus.PENDING_PAYMENT


def test_cancelled_order_rejects_payment(api, click_order, customer):
    order, payment = click_order
    prep = _prepare(api, payment)
    client_for(customer).post(f"/api/v1/orders/{order.id}/cancel/", {}, format="json")
    assert _complete(api, payment, prep["merchant_prepare_id"])["error"] in (-9,)
    payment.refresh_from_db()
    assert payment.status == "CANCELLED"


def test_paid_click_order_cancel_triggers_refund(api, click_order, customer, django_capture_on_commit_callbacks, settings):
    settings.CLICK_MERCHANT_USER_ID = ""
    order, payment = click_order
    prep = _prepare(api, payment)
    _complete(api, payment, prep["merchant_prepare_id"])
    with django_capture_on_commit_callbacks(execute=True):
        client_for(customer).post(f"/api/v1/orders/{order.id}/cancel/", {}, format="json")
    payment.refresh_from_db()
    # Merchant API credentials absent in tests -> stays pending for manual processing
    assert payment.status == "REFUND_PENDING"
    assert PaymentEvent.objects.filter(payment=payment, event="refund.awaiting_manual").exists()


def test_admin_manual_refund(api, click_order, admin_user, customer):
    order, payment = click_order
    prep = _prepare(api, payment)
    _complete(api, payment, prep["merchant_prepare_id"])
    r = client_for(customer).post(f"/api/v1/payments/{payment.id}/refund/", {}, format="json")
    assert r.status_code == 403
    r = client_for(admin_user).post(f"/api/v1/payments/{payment.id}/refund/", {"manual": True, "reason": "test"}, format="json")
    assert r.json()["data"]["status"] == "REFUNDED"


def test_unpaid_click_orders_expire(click_order, sys_settings):
    from datetime import timedelta

    from apps.inventory.models import Stock
    from apps.orders.tasks import expire_unpaid_orders

    order, _ = click_order
    Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(hours=1))
    assert expire_unpaid_orders() == 1
    order.refresh_from_db()
    assert order.status == OrderStatus.CANCELLED
    assert Stock.objects.get().reserved == 0


def test_click_refund_via_merchant_api(api, click_order, customer, admin_user, django_capture_on_commit_callbacks, monkeypatch):
    from apps.payments import click

    calls = []
    monkeypatch.setattr(click.ClickMerchantAPI, "reverse_payment", lambda self, pid: calls.append(pid) or {"error_code": 0, "payment_id": pid})
    order, payment = click_order
    prep = _prepare(api, payment)
    _complete(api, payment, prep["merchant_prepare_id"])
    with django_capture_on_commit_callbacks(execute=True):
        r = client_for(admin_user).post(f"/api/v1/payments/{payment.id}/refund/", {"reason": "customer request"}, format="json")
    assert r.status_code == 200
    payment.refresh_from_db()
    assert calls == ["555001"] and payment.status == "REFUNDED"
