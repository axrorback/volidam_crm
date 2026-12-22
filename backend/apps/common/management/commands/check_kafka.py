"""Verify that this container can reach the private Kafka broker over Tailscale.

    docker compose run --rm payment-consumer python manage.py check_kafka
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from integrations.kafka.config import KafkaConfig


class Command(BaseCommand):
    help = "Check the connection to Kafka and the payment topic."

    def handle(self, *args, **opts):
        from confluent_kafka import KafkaException
        from confluent_kafka.admin import AdminClient

        config = KafkaConfig.from_settings()
        topic = settings.KAFKA_PAYMENT_TOPIC
        try:
            meta = AdminClient(config.common()).list_topics(topic=topic, timeout=10)
        except KafkaException as exc:
            raise CommandError(f"Kafka is unreachable at {config.bootstrap_servers}: {exc}") from exc
        found = meta.topics.get(topic)
        if found is None or found.error:
            raise CommandError(f"Kafka is reachable, but topic {topic!r} is not available: {found.error if found else 'missing'}")
        self.stdout.write(self.style.SUCCESS(f"OK: {topic} has {len(found.partitions)} partition(s)"))
