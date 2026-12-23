# Payment integration

Two methods: **cash** and **Click**. Only the server decides whether an order is paid. A redirect, a return page or the Mini App never marks an order as paid.

## Cash

1. The order is created as `CONFIRMED` with `payment_status = UNPAID`.
2. At handover the courier taps "oldim": `POST /courier/orders/{id}/cash-collected/`. The server compares the amount with the order total and marks the payment `PAID`.
3. A delivery cannot be completed before that.

## Click

Volidam does not implement Click. The owner's ready-made API creates the payment and the owner's Kafka topic confirms it.

```mermaid
sequenceDiagram
  Mini App->>Backend: checkout (CLICK)
  Backend->>Click API: create_payment (adapter)
  Click API-->>Backend: payment link
  Backend-->>Mini App: payment URL, order is PENDING_PAYMENT
  Click API->>Kafka: payment.click (payment.paid)
  Kafka->>payment-consumer: event
  payment-consumer->>Backend DB: payment PAID, order CONFIRMED
```

### The contract

`POST CLICK_API_CREATE_URL`, JSON, no authentication:

```json
{"amount": 35000, "return_url": "https://t.me/...", "external_service_id": "<Volidam order UUID>"}
```

Answer: `201 {"success": true, "payment_link": "https://my.click.uz/..."}`.

The answer has no ID. The paid event carries our `external_service_id` as `order_account`, and that is how the consumer finds the order. The event's `order_id` is the Click API's own ID; it is stored on the payment. `order_status` arrives in lowercase.

### Switching Click on

1. Set `CLICK_API_CREATE_URL` and `CLICK_RETURN_URL` in `.env`.
2. Make one real payment of a small amount and check that the event reaches `payment-consumer`.
3. Set `CLICK_GATEWAY=integrations.click_api.gateways.HttpClickGateway` and run `docker compose up -d`.

Until step 3 customers see only cash. `StubClickGateway` is for tests; production settings refuse to start with it.

### The consumer

`manage.py run_payment_consumer` reads only `payment.click`, in the group `KAFKA_PAYMENT_GROUP`.

| Situation | What happens |
|---|---|
| Valid event | Payment `PAID`, order `CONFIRMED`, customer notified. One DB transaction, then the offset is committed |
| Same event again | Nothing. Events are recognised by an ID derived from their content |
| Bad JSON, wrong format, unknown order or wrong amount | Saved as a dead letter. The topic is not blocked |
| Database down | Nothing is committed. The process restarts and reads the message again |
| `order_account` is not a UUID | Skipped: the topic also carries the owner's other projects |
| A second payment for a paid order | Dead letter `PAID_TWICE`, admins are alerted to return the money |
| Consumer was down | It continues from its last committed offset |
| Paid after the order was cancelled or expired | Payment `REFUND_PENDING`, admins are alerted |

Commands:

```bash
docker compose run --rm payment-consumer python manage.py check_kafka           # is the broker reachable?
docker compose run --rm payment-consumer python manage.py replay_payment_events --help
```

## Refunds

Cancelling a paid Click order sets the payment to `REFUND_PENDING`. Staff return the money in the Click cabinet and then mark it in the admin panel. That action is audited. Volidam does not call Click for refunds, because the contract for it is unknown.
