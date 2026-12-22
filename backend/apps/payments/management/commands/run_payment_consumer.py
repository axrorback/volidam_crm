"""Consume Click payment results from the external ``payment.click`` topic.

    python manage.py run_payment_consumer
"""

import logging
import signal

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.payments.click_events import dead_letter_message, handle_message
from integrations.kafka.config import KafkaConfig
from integrations.kafka.runner import ConsumerRunner

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Consume payment.click events and update payments and orders."

    def handle(self, *args, **opts):
        from confluent_kafka import Consumer

        consumer = Consumer(KafkaConfig.from_settings().consumer(settings.KAFKA_PAYMENT_GROUP))
        consumer.subscribe([settings.KAFKA_PAYMENT_TOPIC])
        runner = ConsumerRunner(consumer, handle=handle_message, dead_letter=dead_letter_message)
        signal.signal(signal.SIGTERM, runner.stop)
        signal.signal(signal.SIGINT, runner.stop)
        logger.info("Payment consumer started", extra={"topic": settings.KAFKA_PAYMENT_TOPIC, "group": settings.KAFKA_PAYMENT_GROUP})
        runner.run()
