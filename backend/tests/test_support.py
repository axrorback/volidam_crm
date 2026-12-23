import pytest

from apps.notifications.models import Notification
from apps.support.models import Conversation

from .conftest import client_for, place_order

pytestmark = pytest.mark.django_db


def test_support_chat_flow(customer, operator_user, address, product, sys_settings):
    order = place_order(customer, address, product)
    c = client_for(customer)
    r = c.post("/api/v1/support/conversations/", {"subject": "Buyurtma kechikmoqda", "topic": "ORDER", "message": "Qachon keladi?", "order_id": str(order.id)}, format="json")
    assert r.status_code == 201
    conv_id = r.json()["data"]["id"]
    op = client_for(operator_user)
    queue = op.get("/api/v1/support/operator/conversations/?scope=unassigned").json()["data"]
    assert queue[0]["id"] == conv_id and queue[0]["operator_unread"] == 1 and queue[0]["order_number"] == order.order_number
    detail = op.get(f"/api/v1/support/operator/conversations/{conv_id}/").json()["data"]
    assert detail["context"]["recent_orders"][0]["order_number"] == order.order_number
    assert op.post(f"/api/v1/support/operator/conversations/{conv_id}/assign/", {}, format="json").json()["data"]["status"] == "ASSIGNED"
    r = op.post(f"/api/v1/support/operator/conversations/{conv_id}/messages/", {"body": "10 daqiqada yetib boradi", "client_id": "m1"}, format="json")
    assert r.status_code == 201
    op.post(f"/api/v1/support/operator/conversations/{conv_id}/messages/", {"body": "10 daqiqada yetib boradi", "client_id": "m1"}, format="json")
    msgs = c.get(f"/api/v1/support/conversations/{conv_id}/").json()["data"]["messages"]
    assert [m["sender_role"] for m in msgs if m["kind"] != "SYSTEM"] == ["CUSTOMER", "OPERATOR"]  # client_id dedupe
    assert Notification.objects.filter(user=customer, type="support.reply").exists()
    assert op.post(f"/api/v1/support/operator/conversations/{conv_id}/status/", {"status": "RESOLVED"}, format="json").json()["data"]["status"] == "RESOLVED"
    assert c.post(f"/api/v1/support/conversations/{conv_id}/rate/", {"rating": 5}, format="json").status_code == 200
    c.post(f"/api/v1/support/conversations/{conv_id}/messages/", {"body": "Yana savol"}, format="json")
    assert Conversation.objects.get(pk=conv_id).status == "ASSIGNED"  # reopened


def test_support_isolation_and_roles(customer, other_customer, operator_user, courier):
    conv = client_for(customer).post("/api/v1/support/conversations/", {"subject": "S", "message": "m"}, format="json").json()["data"]
    assert client_for(other_customer).get(f"/api/v1/support/conversations/{conv['id']}/").status_code == 404
    assert client_for(customer).get("/api/v1/support/operator/conversations/").status_code == 403
    assert client_for(courier).post("/api/v1/support/conversations/", {"subject": "Courier", "message": "help"}, format="json").status_code == 201
    assert client_for(operator_user).post("/api/v1/support/conversations/", {"subject": "x", "message": "y"}, format="json").status_code == 403


def test_operator_permissions(operator_user, admin_user, customer):
    op = client_for(operator_user)
    assert op.get("/api/v1/admin/orders/").status_code == 200
    assert op.get("/api/v1/admin/customers/").status_code == 200
    assert op.get("/api/v1/admin/settings/").status_code == 403
    assert op.get("/api/v1/admin/couriers/").status_code == 403
    assert op.post(f"/api/v1/admin/customers/{customer.id}/suspend/").status_code == 404
    assert op.get("/api/v1/admin/analytics/overview/").status_code == 403


def test_admin_creates_operator(admin_user, api):
    c = client_for(admin_user)
    r = c.post("/api/v1/admin/staff/", {"phone": "+998935550099", "full_name": "Yangi Operator", "password": "Op3rator-Pass!"}, format="json")
    assert r.status_code == 201 and r.json()["data"]["role"] == "OPERATOR"
    r = api.post("/api/v1/auth/staff/login/", {"phone": "+998935550099", "password": "Op3rator-Pass!"}, format="json")
    assert r.json()["data"]["user"]["role"] == "OPERATOR"
    assert c.post("/api/v1/admin/staff/", {"phone": "+998935550098", "full_name": "A", "password": "Op3rator-Pass!", "role": "ADMIN"}, format="json").status_code == 409
