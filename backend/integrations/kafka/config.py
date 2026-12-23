"""Kafka configuration. The broker is external and reachable only over Tailscale."""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings


@dataclass(frozen=True, slots=True)
class KafkaConfig:
    bootstrap_servers: str
    client_id: str = "volidam-backend"
    security_protocol: str = "PLAINTEXT"
    sasl_mechanism: str = ""
    sasl_username: str = ""
    sasl_password: str = ""
    ssl_ca_location: str = ""

    def __post_init__(self) -> None:
        if not self.bootstrap_servers:
            raise ValueError("KAFKA_BOOTSTRAP_SERVERS is not set")
        if self.security_protocol.startswith("SASL") and not (self.sasl_mechanism and self.sasl_username and self.sasl_password):
            raise ValueError(f"{self.security_protocol} requires KAFKA_SASL_MECHANISM, KAFKA_SASL_USERNAME and KAFKA_SASL_PASSWORD")

    def __repr__(self) -> str:  # never print credentials
        return f"KafkaConfig(bootstrap_servers={self.bootstrap_servers!r}, security_protocol={self.security_protocol!r})"

    @classmethod
    def from_settings(cls) -> KafkaConfig:
        return cls(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            client_id=settings.KAFKA_CLIENT_ID,
            security_protocol=settings.KAFKA_SECURITY_PROTOCOL,
            sasl_mechanism=settings.KAFKA_SASL_MECHANISM,
            sasl_username=settings.KAFKA_SASL_USERNAME,
            sasl_password=settings.KAFKA_SASL_PASSWORD,
            ssl_ca_location=settings.KAFKA_SSL_CA_LOCATION,
        )

    def common(self) -> dict:
        conf = {
            "bootstrap.servers": self.bootstrap_servers,
            "client.id": self.client_id,
            "security.protocol": self.security_protocol,
        }
        if self.security_protocol.startswith("SASL"):
            conf |= {"sasl.mechanism": self.sasl_mechanism, "sasl.username": self.sasl_username, "sasl.password": self.sasl_password}
        if self.ssl_ca_location:
            conf["ssl.ca.location"] = self.ssl_ca_location
        return conf

    def producer(self) -> dict:
        return self.common() | {"enable.idempotence": True, "acks": "all", "linger.ms": 5, "compression.type": "lz4"}

    def consumer(self, group_id: str) -> dict:
        return self.common() | {
            "group.id": group_id,
            # Offsets are committed by hand, only after the database commit.
            "enable.auto.commit": False,
            "auto.offset.reset": "earliest",
        }


_producer = None


def get_producer():
    global _producer
    if _producer is None:
        from confluent_kafka import Producer

        _producer = Producer(KafkaConfig.from_settings().producer())
    return _producer


DOMAIN_TOPICS = ["orders", "payments", "deliveries", "notifications", "inventory", "audit", "support"]


def domain_topic(name: str) -> str:
    return f"{settings.KAFKA_TOPIC_PREFIX}.{name}"
