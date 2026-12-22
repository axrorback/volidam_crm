"""Run an idempotent Kafka consumer group.

    python manage.py run_kafka_consumer --consumer notifications

Messages whose handlers keep failing are retried ``--max-retries`` times and
then sent to the ``<prefix>.dlq`` topic and the DeadLetterEvent table.
"""

import json
import logging
import signal
import time

from django.core.management.base import BaseCommand, CommandError

from apps.events.registry import consumers, dead_letter, handle_envelope
from config.kafka import ALL_TOPICS, consumer_config, get_producer, topic

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Consume Volidam domain events from Kafka."

    def add_arguments(self, parser):
        parser.add_argument("--consumer", required=True, help=f"One of: {', '.join(consumers())}")
        parser.add_argument("--max-retries", type=int, default=5)

    def handle(self, *args, **opts):
        from confluent_kafka import Consumer, KafkaException

        name = opts["consumer"]
        if name not in consumers():
            raise CommandError(f"Unknown consumer {name}")
        consumer = Consumer(consumer_config(name))
        consumer.subscribe([topic(t) for t in ALL_TOPICS if t != "dlq"])
        running = True

        def stop(*_):
            nonlocal running
            running = False

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        self.stdout.write(f"Consumer '{name}' started")
        try:
            while running:
                msg = consumer.poll(1.0)
                if msg is None:
                    continue
                if msg.error():
                    logger.error("Kafka error", extra={"error": str(msg.error())})
                    continue
                try:
                    envelope = json.loads(msg.value())
                except ValueError:
                    dead_letter(name, {"raw": msg.value().decode(errors="replace")}, "invalid JSON")
                    consumer.commit(msg)
                    continue
                for attempt in range(1, opts["max_retries"] + 1):
                    try:
                        handle_envelope(name, envelope)
                        break
                    except Exception as exc:
                        logger.warning("Handler failed", extra={"event_id": envelope.get("event_id"), "attempt": attempt})
                        if attempt == opts["max_retries"]:
                            dead_letter(name, envelope, repr(exc))
                            get_producer().produce(topic("dlq"), value=json.dumps({"consumer": name, "envelope": envelope, "error": repr(exc)}).encode())
                            get_producer().flush(5)
                        else:
                            time.sleep(min(2 ** attempt, 30))
                consumer.commit(msg)
        except KafkaException as exc:
            raise CommandError(str(exc)) from exc
        finally:
            consumer.close()
