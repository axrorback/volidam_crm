"""Cash that differs from the order total, the balance it leaves, and couriers' notes."""

from decimal import Decimal

import pytest

from apps.dispatch.engine import run_dispatch
from apps.dispatch.services import accept_offer
from apps.notifications.models import Notification
from apps.payments.balance import customer_balance
from apps.payments.models import BalanceEntry
from apps.payments.services import request_refund
from apps.telegram_accounts.messages import render

from .conftest import client_for, pay_with_click, place_order

pytestmark = pytest.mark.django_db


@pytest.fixture
def deliver(customer, address, product, courier):
    """Orders 2 × 15 000 + 5 000 delivery = 35 000 and takes it to the door; with ``cash`` also delivers it."""

    def run(cash=None, note="", method="CASH"):
        order = place_order(customer, address, product, qty=2, method=method)
        if method == "CLICK":
            pay_with_click(order.payments.get())
        accept_offer(run_dispatch(order.id)[0].id, courier)
        c = client_for(courier)
        c.post(f"/api/v1/courier/orders/{order.id}/pickup/")
        c.post(f"/api/v1/courier/orders/{order.id}/start/")
        if cash is not None:
            r = c.post(f"/api/v1/courier/orders/{order.id}/complete/", {"cash_amount": cash, "note": note}, format="json")
            assert r.status_code == 201, r.content
        order.refresh_from_db()
        return order

    return run


def _courier_view(courier, order):
    return client_for(courier).get(f"/api/v1/courier/orders/{order.id}/").json()["data"]


def test_debt_is_carried_to_the_next_order_and_paid_there(deliver, courier, customer):
    first = deliver("32000")
    assert (first.status, first.payment_status, first.total_amount) == ("DELIVERED", "PAID", Decimal("35000"))
    assert customer_balance(customer.pk) == Decimal("-3000")
    assert client_for(customer).get("/api/v1/customers/me/").json()["data"]["balance"] == "-3000.00"

    second = deliver()
    assert _courier_view(courier, second)["settlement"] == {"collected": None, "balance": "-3000.00", "due": "38000.00"}
    assert second.total_amount == Decimal("35000")
    client_for(courier).post(f"/api/v1/courier/orders/{second.id}/complete/", {"cash_amount": "38000"}, format="json")
    assert customer_balance(customer.pk) == 0


def test_overpayment_makes_the_next_order_cheaper_at_the_door(deliver, courier, customer):
    deliver("37000")
    assert customer_balance(customer.pk) == Decimal("2000")
    assert _courier_view(courier, deliver())["settlement"]["due"] == "33000.00"


def test_exact_cash_leaves_no_entry(deliver):
    deliver("35000")
    assert not BalanceEntry.objects.exists()


def test_nothing_is_owed_before_the_delivery_ends(deliver, courier, customer, admin_user):
    order = deliver()
    client_for(courier).post(f"/api/v1/courier/orders/{order.id}/cash-collected/", {"amount": "20000"}, format="json")
    client_for(courier).post(f"/api/v1/courier/orders/{order.id}/fail/", {"reason": "CUSTOMER_REFUSED"}, format="json")
    client_for(admin_user).post(f"/api/v1/admin/orders/{order.id}/status/", {"action": "returned"}, format="json")
    payment = request_refund(order.payments.get().id, admin_user)
    assert payment.refund_amount == Decimal("20000") and customer_balance(customer.pk) == 0


@pytest.mark.parametrize(("cash", "refunded", "left"), [("32000", "32000", "0"), ("37000", "35000", "2000")])
def test_refund_of_a_delivered_order(deliver, customer, admin_user, cash, refunded, left):
    payment = request_refund(deliver(cash).payments.get().id, admin_user)
    assert payment.refund_amount == Decimal(refunded) and customer_balance(customer.pk) == Decimal(left)


def test_cash_is_not_taken_for_a_click_order(deliver, courier):
    order = deliver(method="CLICK")
    r = client_for(courier).post(f"/api/v1/courier/orders/{order.id}/complete/", {"cash_amount": "1000"}, format="json")
    assert r.json()["error"]["code"] == "NOT_CASH_ORDER"
    assert _courier_view(courier, order)["settlement"]["due"] == "0.00"


def test_note_reaches_the_next_delivery_and_admin_but_never_the_customer(deliver, courier, customer, admin_user):
    first = deliver("35000", note="  Domofon ishlamaydi  ")
    assert _courier_view(courier, first)["courier_note"] == "Domofon ishlamaydi"
    assert _courier_view(courier, first)["customer_notes"] == []
    second = deliver()
    note = _courier_view(courier, second)["customer_notes"][0]
    assert (note["text"], note["order_number"], note["courier_name"]) == ("Domofon ishlamaydi", first.order_number, courier.full_name)
    admin = client_for(admin_user)
    assert admin.get(f"/api/v1/admin/customers/{customer.id}/").json()["data"]["courier_notes"][0]["text"] == "Domofon ishlamaydi"
    assert len(admin.get(f"/api/v1/admin/orders/{second.id}/").json()["data"]["customer_notes"]) == 1
    for path in (f"/orders/{first.id}/", f"/orders/{first.id}/tracking/", "/customers/me/"):
        assert "Domofon" not in client_for(customer).get(f"/api/v1{path}").content.decode()


def test_balance_and_notes_are_hidden_once_the_courier_is_done(deliver, courier):
    order = deliver("30000", note="Izoh")
    data = _courier_view(courier, order)
    assert data["settlement"] == {"collected": "30000.00", "balance": None, "due": "0.00"} and data["customer_notes"] == []


def test_admin_sees_and_settles_balances(deliver, admin_user, operator_user, customer, other_customer, courier):
    order = deliver("32000")
    admin = client_for(admin_user)
    rows = admin.get("/api/v1/admin/customers/?balance=debt&ordering=balance").json()["data"]["results"]
    assert [(r["id"], r["balance"], r["order_count"]) for r in rows] == [(str(customer.id), "-3000.00", 1)]
    assert admin.get("/api/v1/admin/customers/?balance=credit").json()["data"]["count"] == 0
    assert admin.get("/api/v1/admin/customers/balance-summary/").json()["data"] == {"debt": "3000.00", "credit": "0.00", "debtors": 1, "creditors": 0}
    row = admin.get(f"/api/v1/admin/payments/?method=CASH&status=PAID&search={customer.phone[1:]}").json()["data"]["results"][0]
    assert (row["amount"], row["collected_amount"], row["collected_by_name"]) == ("35000.00", "32000.00", courier.full_name)
    assert admin.get(f"/api/v1/admin/orders/{order.id}/").json()["data"]["customer_balance"] == "-3000.00"

    url = f"/api/v1/admin/customers/{customer.id}/balance-entries/"
    body = {"amount": "3000", "comment": "Kartaga o'tkazdi"}
    assert client_for(operator_user).post(url, body, format="json").status_code == 403
    assert admin.post(url, {"amount": "0"}, format="json").json()["error"]["code"] == "INVALID_AMOUNT"
    assert admin.post(url, body, format="json").status_code == 201
    assert customer_balance(customer.pk) == 0
    entries = admin.get(url).json()["data"]["results"]
    assert [(e["kind"], e["amount"], e["order_number"]) for e in entries] == [("MANUAL", "3000.00", None), ("ORDER", "-3000.00", order.order_number)]
    assert "3000 so'm qabul qilindi" in Notification.objects.get(user=customer, type="balance.adjusted").body


def test_courier_statistics_count_the_cash_really_taken(deliver, courier, admin_user):
    deliver("32000")
    deliver("38000")
    assert client_for(courier).get("/api/v1/courier/statistics/").json()["data"]["cash_collected"] == "70000.00"
    row = client_for(admin_user).get("/api/v1/admin/analytics/couriers/?preset=today").json()["data"]["couriers"][0]
    assert row["cash_collected"] == "70000.00" and row["delivered"] == 2


def test_customer_messages_name_the_debt(deliver, customer):
    order = deliver("32000")

    def text(type_, order):
        return render(Notification(user=customer, type=type_, title="", body="", data={"order_id": str(order.id)}))[0]

    delivered = text("order.delivered", order)
    assert "Kuryer oldi: 32 000 so'm" in delivered and "Qarzingiz: <b>3 000 so'm</b>" in delivered
    assert "Kuryerga berasiz: <b>38 000 so'm</b>" in text("order.created", deliver())
