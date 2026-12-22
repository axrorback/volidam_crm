"""Runs against a real broker (CI starts a disposable one). Never points at the production broker."""

import json
import os
import uuid

import pytest

from apps.payments.click_events import dead_letter_message, handle_message
from apps.payments.models import PaymentEvent
from integrations.kafka.config import KafkaConfig
from integrations.kafka.runner import ConsumerRunner

from .conftest import paid_event, place_order

BOOTSTRAP = os.environ.get("KAFKA_TEST_BOOTSTRAP_SERVERS", "")
pytestmark = [pytest.mark.kafka, pytest.mark.django_db, pytest.mark.skipif(not BOOTSTRAP, reason="KAFKA_TEST_BOOTSTRAP_SERVERS is not set")]


def test_offsets_survive_a_restart(customer, address, product, sys_settings):
    from confluent_kafka import Consumer, Producer, TopicPartition
    from confluent_kafka.admin import AdminClient, NewTopic

    payment = place_order(customer, address, product, method="CLICK").payments.get()
    topic, config = f"test.payment.click.{uuid.uuid4().hex}", KafkaConfig(BOOTSTRAP)
    admin = AdminClient(config.common())  # must outlive its futures
    for f in admin.create_topics([NewTopic(topic, 1, 1)]).values():
        f.result(20)
    producer = Producer(config.producer())
    for body in (b"poison", json.dumps(paid_event(payment)).encode(), json.dumps(paid_event(payment)).encode()):
        producer.produce(topic, body)
    producer.flush(20)

    def consume(count: int) -> int:
        """Handle up to ``count`` messages with a fresh process-like consumer; return the committed offset."""
        consumer = Consumer(config.consumer(f"{topic}.group"))
        consumer.subscribe([topic])
        runner = ConsumerRunner(consumer, handle=handle_message, dead_letter=dead_letter_message, refresh_connections=lambda: None)
        handled = idle = 0
        while handled < count and idle < 30:
            if runner.poll_once(1.0):
                handled += 1
            else:
                idle += 1
        offset = consumer.committed([TopicPartition(topic, 0)], timeout=10)[0].offset
        consumer.close()
        return offset

    assert consume(2) == 2  # poison message, then the payment
    payment.refresh_from_db()
    assert payment.status == "PAID"
    assert consume(1) == 3  # after the restart only the duplicate is left
    assert PaymentEvent.objects.filter(event="click.paid").count() == 1
