"""The payment.click topic: schema, business rules, idempotency and offsets."""

import json
from decimal import Decimal

import pytest
from django.db import OperationalError

from apps.events.models import DeadLetterEvent, OutboxEvent
from apps.notifications.models import Notification
from apps.orders.models import OrderStatus
from apps.payments import click_events
from apps.payments.click_events import Outcome, apply_paid_event, dead_letter_message, handle_message, replay
from apps.payments.models import PaymentEvent
from integrations.kafka.config import KafkaConfig
from integrations.kafka.payment_events import InvalidPaymentEvent, decode, parse
from integrations.kafka.runner import ConsumerRunner, PermanentError

from .conftest import PAYMENT_FIXTURES, FakeMessage, client_for, paid_event, place_order

INVALID = json.loads((PAYMENT_FIXTURES / "invalid.json").read_text())


class FakeConsumer:
    """Keeps a committed offset like a broker does, so a restart can be simulated."""

    def __init__(self, messages, committed=0):
        self.messages, self.committed, self.position, self.closed = messages, committed, committed, False

    def poll(self, timeout):
        if self.position >= len(self.messages):
            return None
        self.position += 1
        return self.messages[self.position - 1]

    def commit(self, message, asynchronous):
        assert asynchronous is False
        self.committed = message.offset() + 1

    def close(self):
        self.closed = True


def drain(consumer, handle=handle_message, **kw):
    runner = ConsumerRunner(consumer, handle=handle, dead_letter=dead_letter_message, sleep=lambda s: None, refresh_connections=lambda: None, **kw)
    while runner.poll_once(0):
        pass


# --- schema ------------------------------------------------------------------

def test_owner_sample_event_is_valid():
    event = parse(paid_event())
    assert (event.order_id, event.order_account, event.amount_uzs) == ("ORDER_UUID", "Shohijahon", Decimal(1000))
    assert event.paid_at.isoformat() == "2026-12-22T12:00:00+05:00"
    assert event.event_id == parse(paid_event()).event_id != parse(paid_event(order_id="other")).event_id


@pytest.mark.parametrize("case", INVALID, ids=[c["why"] for c in INVALID])
def test_invalid_events_are_rejected(case):
    data = {k: v for k, v in paid_event().items() if k not in case.get("remove", [])} | case.get("set", {})
    with pytest.raises(InvalidPaymentEvent) as exc:
        parse(data)
    assert exc.value.code == case["code"]


@pytest.mark.parametrize("raw", [None, b"", b"not json", b"\xff\xfe", b"[]", b'"text"'])
def test_undecodable_messages_are_rejected(raw):
    with pytest.raises(InvalidPaymentEvent):
        decode(raw)


def test_kafka_config_hides_and_requires_credentials():
    config = KafkaConfig("h:1", security_protocol="SASL_SSL", sasl_mechanism="SCRAM-SHA-512", sasl_username="u", sasl_password="s3cret")
    assert "s3cret" not in repr(config) and config.common()["sasl.password"] == "s3cret"
    assert config.consumer("g")["enable.auto.commit"] is False
    with pytest.raises(ValueError):
        KafkaConfig("h:1", security_protocol="SASL_SSL")
    with pytest.raises(ValueError):
        KafkaConfig("")


# --- business rules ----------------------------------------------------------

@pytest.fixture
def order(customer, address, product, sys_settings):
    return place_order(customer, address, product, method="CLICK")


@pytest.fixture
def payment(order):
    return order.payments.get()


@pytest.mark.django_db
def test_paid_event_confirms_payment_and_order(order, payment):
    drain(FakeConsumer([FakeMessage(paid_event(payment))]))
    order.refresh_from_db()
    payment.refresh_from_db()
    assert payment.status == order.payment_status == "PAID" and payment.paid_at.isoformat() == "2026-12-22T07:00:00+00:00"
    assert order.status == OrderStatus.READY_FOR_DISPATCH
    assert list(order.history.values_list("new_status", flat=True)) == ["PENDING_PAYMENT", "CONFIRMED", "READY_FOR_DISPATCH"]


@pytest.mark.django_db
def test_event_as_the_click_api_really_sends_it(order, payment):
    """Lowercase status, and an order_id that Volidam has never seen."""
    event = parse(paid_event(payment, order_status="paid", paid_at="2026-12-22T12:00:00.123456+05:00"))
    assert apply_paid_event(event) == Outcome.PAID
    payment.refresh_from_db()
    assert payment.provider_order_id == event.order_id and event.order_account == str(order.pk)


@pytest.mark.django_db
def test_payments_of_other_projects_are_skipped(payment):
    consumer = FakeConsumer([FakeMessage(paid_event()), FakeMessage(paid_event(payment), 1)])
    drain(consumer)
    payment.refresh_from_db()
    assert payment.status == "PAID" and consumer.committed == 2 and not DeadLetterEvent.objects.exists()


@pytest.mark.django_db
def test_second_payment_for_a_paid_order_alerts_staff(payment, admin_user):
    drain(FakeConsumer([FakeMessage(paid_event(payment)), FakeMessage(paid_event(payment, order_id="another-click-payment"), 1)]))
    assert DeadLetterEvent.objects.get().envelope["code"] == "PAID_TWICE"
    assert Notification.objects.filter(user=admin_user, type="payment.dead_letter").count() == 1


@pytest.mark.django_db
def test_repeated_event_changes_nothing(payment):
    drain(FakeConsumer([FakeMessage(paid_event(payment), offset=i) for i in range(3)]))
    assert PaymentEvent.objects.filter(event="click.paid").count() == 1
    assert OutboxEvent.objects.filter(event_type="payment.succeeded").count() == 1
    assert not DeadLetterEvent.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize(("override", "code"), [
    ({"amount_uzs": "1"}, "AMOUNT_MISMATCH"), ({"order_account": "3f0d5f0e-6c0b-4c38-9a53-0a5f6d0c1c11"}, "ORDER_NOT_FOUND"), ({"provider": "payme"}, "UNSUPPORTED_PROVIDER"),
])
def test_bad_event_is_dead_lettered_and_does_not_block_the_topic(order, payment, admin_user, override, code):
    consumer = FakeConsumer([FakeMessage(paid_event(payment, **override), 0), FakeMessage(paid_event(payment), 1)])
    drain(consumer)
    record = DeadLetterEvent.objects.get()
    assert record.envelope["code"] == code and record.envelope["source"] == {"topic": "payment.click", "partition": 0, "offset": 0}
    assert Notification.objects.filter(user=admin_user, type="payment.dead_letter").count() == 1
    payment.refresh_from_db()
    assert payment.status == "PAID" and consumer.committed == 2


@pytest.mark.django_db
def test_poison_bytes_are_kept_for_inspection():
    drain(FakeConsumer([FakeMessage(b"\x00broken")]))
    assert "broken" in DeadLetterEvent.objects.get().envelope["raw"]


@pytest.mark.django_db
def test_money_for_a_cancelled_order_is_marked_for_refund(order, payment, customer, admin_user):
    client_for(customer).post(f"/api/v1/orders/{order.id}/cancel/", {}, format="json")
    drain(FakeConsumer([FakeMessage(paid_event(payment), i) for i in range(2)]))
    order.refresh_from_db()
    payment.refresh_from_db()
    assert order.status == OrderStatus.CANCELLED and payment.status == "REFUND_PENDING"
    assert Notification.objects.filter(user=admin_user, type="payment.refund_needed").count() == 1


@pytest.mark.django_db
def test_customer_return_does_not_mark_the_order_paid(order, customer):
    c = client_for(customer)
    c.post("/api/v1/payments/click/initialize/", {"order_id": str(order.id)}, format="json")
    assert c.get(f"/api/v1/orders/{order.id}/").json()["data"]["payment_status"] == "PENDING"
    for path in ("prepare", "complete"):  # the old direct Click callbacks are gone
        assert c.post(f"/api/v1/payments/click/{path}/", {}).status_code == 404


# --- failures and restarts ---------------------------------------------------

@pytest.mark.django_db
def test_temporary_failure_is_retried_before_committing(payment):
    calls = []

    def flaky(msg):
        calls.append(1)
        if len(calls) < 3:
            raise OperationalError("db is down")
        handle_message(msg)

    consumer = FakeConsumer([FakeMessage(paid_event(payment))])
    drain(consumer, handle=flaky)
    payment.refresh_from_db()
    assert len(calls) == 3 and payment.status == "PAID" and consumer.committed == 1


@pytest.mark.django_db
def test_outage_leaves_the_offset_so_a_restart_reads_the_event_again(payment):
    messages = [FakeMessage(paid_event(payment))]

    def down(msg):
        raise OperationalError("db is down")

    first = FakeConsumer(messages)
    with pytest.raises(OperationalError):
        drain(first, handle=down, max_attempts=2)
    assert first.committed == 0 and not DeadLetterEvent.objects.exists()
    drain(FakeConsumer(messages, committed=first.committed))
    payment.refresh_from_db()
    assert payment.status == "PAID"


@pytest.mark.django_db
def test_crash_between_db_commit_and_offset_commit_is_safe(payment, monkeypatch):
    messages = [FakeMessage(paid_event(payment))]
    first = FakeConsumer(messages)
    monkeypatch.setattr(first, "commit", lambda **kw: (_ for _ in ()).throw(RuntimeError("killed")))
    with pytest.raises(RuntimeError):
        drain(first)
    drain(FakeConsumer(messages, committed=0))
    assert PaymentEvent.objects.filter(event="click.paid").count() == 1


@pytest.mark.django_db
def test_failure_inside_the_transaction_rolls_everything_back(order, payment, monkeypatch):
    monkeypatch.setattr("apps.orders.services.confirm_after_payment", lambda order: 1 / 0)
    drain(FakeConsumer([FakeMessage(paid_event(payment))]), max_attempts=2)
    payment.refresh_from_db()
    order.refresh_from_db()
    assert payment.status == "PENDING" and order.status == OrderStatus.PENDING_PAYMENT
    record = DeadLetterEvent.objects.get()
    assert record.envelope["code"] == "HANDLER_ERROR"
    monkeypatch.undo()
    assert replay(record) == Outcome.PAID
    payment.refresh_from_db()
    record.refresh_from_db()
    assert payment.status == "PAID" and record.resolved_at


@pytest.mark.django_db
def test_replaying_a_bad_event_fails_again(payment):
    drain(FakeConsumer([FakeMessage(paid_event(payment, amount_uzs="5"))]))
    with pytest.raises(PermanentError):
        replay(DeadLetterEvent.objects.get())
    assert DeadLetterEvent.objects.get().resolved_at is None


def test_runner_stops_cleanly():
    consumer = FakeConsumer([])
    runner = ConsumerRunner(consumer, handle=None, dead_letter=None)
    consumer.poll = lambda timeout: runner.stop()
    runner.run()
    assert consumer.closed and click_events.CONSUMER == "payment.click"
