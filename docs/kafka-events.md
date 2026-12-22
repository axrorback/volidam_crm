# Kafka events

Volidam uses the **transactional outbox** pattern: domain code calls `emit_event()` inside the same database transaction as the state change, writing an `OutboxEvent` row. A relay publishes those rows to Kafka. This guarantees that an event exists if and only if the change was committed.

## Pipeline

```mermaid
flowchart LR
  S[services.py<br/>transaction.atomic] -->|INSERT outbox| PG[(events_outboxevent)]
  B[Celery beat every 2 s] --> RL[publish_pending]
  RL -->|SELECT ... FOR UPDATE SKIP LOCKED| PG
  RL -->|idempotent producer, acks=all| K[(Kafka)]
  K --> C1[run_kafka_consumer --consumer notifications]
  K --> C2[run_kafka_consumer --consumer audit]
  C1 & C2 -->|ProcessedEvent unique| PG
  C1 & C2 -->|after N failures| DLQ[(volidam.dlq + DeadLetterEvent)]
```

* **Relay** (`apps/events/relay.py`): batches of `OUTBOX_BATCH_SIZE`, row locks with `SKIP LOCKED` so several workers can run safely. Failed publishes back off exponentially (`2^n` s, max 300 s); after `OUTBOX_MAX_RETRIES` the event is marked `DEAD` and copied to `DeadLetterEvent`.
* **Producer** (`config/kafka.py`): `enable.idempotence=true`, `acks=all`. Message key = `aggregate_id`, so all events for one order are ordered within a partition.
* **Consumers** (`manage.py run_kafka_consumer --consumer <group>`): manual commits after processing; **exactly-once effect** via a `ProcessedEvent(consumer, event_id)` unique row written in the same transaction as the handler. Handler failures are retried `--max-retries` times (default 5), then sent to `<prefix>.dlq` and `DeadLetterEvent`.
* `KAFKA_ENABLED=false` (development/tests): the relay calls the same handlers in-process, still with `ProcessedEvent` idempotency, so behaviour is identical without a broker.

## Envelope

```json
{
  "event_id": "1b9a6c1e-…",
  "event_type": "order.status_changed",
  "schema_version": 1,
  "aggregate_type": "order",
  "aggregate_id": "8f0c…",
  "occurred_at": "2026-12-20T10:15:03.120Z",
  "payload": { "order_id": "8f0c…", "order_number": "VD-000123", "status": "ON_THE_WAY", "previous_status": "PICKED_UP" }
}
```

Payloads contain IDs and business fields only; never tokens, OTP codes, secrets or full phone numbers.

## Topics

Topic = `${KAFKA_TOPIC_PREFIX}.<suffix>` (default prefix `volidam`), chosen by the event-type prefix.

| Topic | Event types |
|---|---|
| `volidam.orders` | `order.created`, `order.status_changed`, `order.cancelled`, `order.failed_delivery` |
| `volidam.payments` | `payment.initiated`, `payment.succeeded`, `payment.failed`, `payment.refunded` |
| `volidam.deliveries` | `courier.assigned`, `courier.accepted`, `delivery.completed`, `delivery.location_mismatch` |
| `volidam.inventory` | `inventory.changed` |
| `volidam.notifications`, `volidam.audit`, `volidam.support` | reserved for future producers |
| `volidam.dlq` | dead letters from consumers |

## Consumers

| Group | Handles | Effect |
|---|---|---|
| `notifications` | `order.status_changed`, `payment.succeeded`, `payment.failed`, `courier.assigned`, `delivery.location_mismatch`, `order.failed_delivery` | In-app notification + FCM push to the customer / admins |
| `audit` | `order.created`, `order.status_changed`, `payment.*`, `courier.assigned`, `delivery.completed`, `delivery.location_mismatch` | Append-only `AuditLog` rows |

Adding a consumer: decorate a function with `@handles("event.type", consumer="<group>")` in an app's `handlers.py`, add a compose service running `run_kafka_consumer --consumer <group>`.

## Operations

* Kafka in `docker-compose.yml` is a single KRaft broker (replication factor 1). For production use at least 3 brokers or a managed Kafka and raise replication.
* Inspect dead letters: Django admin → *Dead letter events*, or `docker compose exec kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server kafka:9092 --topic volidam.dlq --from-beginning`.
* Replay: fix the handler, then set the outbox row back to `PENDING` (relay) or re-run the handler from the DLQ envelope; `ProcessedEvent` prevents double effects.
