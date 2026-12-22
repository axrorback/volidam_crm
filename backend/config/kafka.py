"""Kafka client factory (confluent-kafka). Imported lazily so the web process
does not need a broker when KAFKA_ENABLED is false."""

from __future__ import annotations

from django.conf import settings


def producer_config() -> dict:
    return {
        "bootstrap.servers": settings.KAFKA_BOOTSTRAP_SERVERS,
        "client.id": settings.KAFKA_CLIENT_ID,
        "enable.idempotence": True,
        "acks": "all",
        "linger.ms": 5,
        "compression.type": "lz4",
    }


def consumer_config(group_id: str) -> dict:
    return {
        "bootstrap.servers": settings.KAFKA_BOOTSTRAP_SERVERS,
        "group.id": f"{settings.KAFKA_TOPIC_PREFIX}.{group_id}",
        "enable.auto.commit": False,
        "auto.offset.reset": "earliest",
    }


_producer = None


def get_producer():
    global _producer
    if _producer is None:
        from confluent_kafka import Producer

        _producer = Producer(producer_config())
    return _producer


ALL_TOPICS = ["orders", "payments", "deliveries", "notifications", "inventory", "audit", "support", "dlq"]


def topic(name: str) -> str:
    return f"{settings.KAFKA_TOPIC_PREFIX}.{name}"
