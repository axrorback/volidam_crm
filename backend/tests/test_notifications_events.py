import pytest
from django.db import transaction

from apps.events.models import OutboxEvent, ProcessedEvent
from apps.events.registry import handle_envelope
from apps.notifications.models import Broadcast, Device, Notification
from apps.notifications.push import InMemoryPushProvider
from apps.notifications.tasks import send_broadcast

from .conftest import client_for, place_order, run_outbox

pytestmark = pytest.mark.django_db


def test_outbox_written_in_same_transaction(customer, address, product, sys_settings):
    try:
        with transaction.atomic():
            place_order(customer, address, product)
            assert OutboxEvent.objects.filter(event_type="order.created").exists()
            raise RuntimeError("rollback")
    except RuntimeError:
        pass
    assert not OutboxEvent.objects.filter(event_type="order.created").exists()


def test_relay_publishes_and_consumers_are_idempotent(customer, address, product, sys_settings):
    place_order(customer, address, product)
    run_outbox()
    assert not OutboxEvent.objects.exclude(status="PUBLISHED").exists()
    confirmed = Notification.objects.filter(user=customer, type="order.confirmed")
    assert confirmed.count() == 1
    ev = OutboxEvent.objects.filter(event_type="order.status_changed", payload__new_status="CONFIRMED").get()
    assert handle_envelope("notifications", ev.envelope()) is False  # duplicate delivery ignored
    assert confirmed.count() == 1
    assert ProcessedEvent.objects.filter(event_id=ev.id, consumer="notifications").count() == 1


def test_failing_handler_retries_then_dead_letters(customer, address, product, sys_settings, monkeypatch, settings):
    from apps.events import handlers
    from apps.events.models import DeadLetterEvent
    from apps.events.registry import _handlers

    settings.OUTBOX_MAX_RETRIES = 2

    def boom(envelope):
        raise ValueError("handler failed")

    monkeypatch.setitem(_handlers["notifications"], "order.created", [boom])
    place_order(customer, address, product)
    from apps.events.relay import publish_pending

    publish_pending()
    OutboxEvent.objects.update(next_attempt_at=None)
    publish_pending()
    ev = OutboxEvent.objects.get(event_type="order.created")
    assert ev.status == "DEAD" and ev.retry_count == 2
    assert DeadLetterEvent.objects.filter(event_id=ev.id).exists()
    assert handlers  # keep import


def test_push_sent_and_invalid_tokens_cleaned(customer, address, product, sys_settings, django_capture_on_commit_callbacks):
    c = client_for(customer)
    r = c.post("/api/v1/devices/register/", {"fcm_token": "tok-good", "platform": "android", "device_id": "d1"}, format="json")
    assert r.status_code == 201
    c.post("/api/v1/devices/register/", {"fcm_token": "tok-bad", "platform": "ios", "device_id": "d2"}, format="json")
    InMemoryPushProvider.invalid_tokens.add("tok-bad")
    place_order(customer, address, product)
    with django_capture_on_commit_callbacks(execute=True):
        run_outbox()
    assert any(m.token == "tok-good" for m in InMemoryPushProvider.sent)
    assert not Device.objects.get(fcm_token="tok-bad").is_active


def test_fcm_token_refresh_replaces_old_token(customer):
    c = client_for(customer)
    c.post("/api/v1/devices/register/", {"fcm_token": "old", "platform": "android", "device_id": "phone"}, format="json")
    c.post("/api/v1/devices/register/", {"fcm_token": "new", "platform": "android", "device_id": "phone"}, format="json")
    assert list(Device.objects.filter(is_active=True).values_list("fcm_token", flat=True)) == ["new"]


def test_notification_api(customer):
    for i in range(3):
        Notification.objects.create(user=customer, type="test", title=f"t{i}", body="b")
    c = client_for(customer)
    assert c.get("/api/v1/notifications/unread-count/").json()["data"]["unread"] == 3
    nid = c.get("/api/v1/notifications/").json()["data"]["results"][0]["id"]
    assert c.patch(f"/api/v1/notifications/{nid}/read/").json()["data"]["is_read"]
    assert c.post("/api/v1/notifications/read-all/").json()["data"]["updated"] == 2
    assert c.get("/api/v1/notifications/unread-count/").json()["data"]["unread"] == 0


def test_broadcast(customer, other_customer, courier, admin_user, django_capture_on_commit_callbacks):
    from apps.notifications.models import Device

    Device.objects.create(user=customer, fcm_token="c1", platform="android")
    Device.objects.create(user=courier, fcm_token="k1", platform="android")
    c = client_for(admin_user)
    assert c.get("/api/v1/admin/broadcasts/audience-count/?audience=CUSTOMERS").json()["data"]["count"] == 2
    b = c.post("/api/v1/admin/broadcasts/", {"title": "Aksiya", "message": "19L suv chegirmada", "audience": "CUSTOMERS"}, format="json").json()["data"]
    with django_capture_on_commit_callbacks(execute=True):
        r = c.post(f"/api/v1/admin/broadcasts/{b['id']}/send/")
    assert r.status_code == 200
    b = Broadcast.objects.get(pk=b["id"])
    assert b.status == "SENT" and b.recipient_count == 2 and b.attempt_count == 1 and b.success_count == 1
    assert Notification.objects.filter(type="broadcast").count() == 2
    assert not Notification.objects.filter(type="broadcast", user=courier).exists()
    assert client_for(customer).post("/api/v1/admin/broadcasts/", {"title": "x", "message": "y", "audience": "EVERYONE"}, format="json").status_code == 403
    send_broadcast(str(b.id))  # re-running is a no-op
    assert Notification.objects.filter(type="broadcast").count() == 2
