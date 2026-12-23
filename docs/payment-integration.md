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
  Click API-->>Backend: payment URL, order_id
  Backend-->>Mini App: payment URL, order is PENDING_PAYMENT
  Click API->>Kafka: payment.click (payment.paid)
  Kafka->>payment-consumer: event
  payment-consumer->>Backend DB: payment PAID, order CONFIRMED
```

### Connecting the real API

The contract is not known yet, so the default gateway (`UnconfiguredClickGateway`) hides Click from customers. When the contract arrives:

1. Add `HttpClickGateway(ClickPaymentGateway)` to `backend/integrations/click_api/gateways.py`. Read its URL and credentials from environment variables.
2. Return a `PaymentSession` with the payment URL and the API's own order ID (`provider_order_id`). The consumer finds the payment by that ID, or by Volidam's order UUID.
3. Set `CLICK_GATEWAY=integrations.click_api.gateways.HttpClickGateway`.

Nothing else changes. `StubClickGateway` is for tests; production settings refuse to start with it.

### The consumer

`manage.py run_payment_consumer` reads only `payment.click`, in the group `KAFKA_PAYMENT_GROUP`.

| Situation | What happens |
|---|---|
| Valid event | Payment `PAID`, order `CONFIRMED`, customer notified. One DB transaction, then the offset is committed |
| Same event again | Nothing. Events are recognised by an ID derived from their content |
| Bad JSON, wrong format, unknown order or wrong amount | Saved as a dead letter. The topic is not blocked |
| Database down | Nothing is committed. The process restarts and reads the message again |
| Consumer was down | It continues from its last committed offset |
| Paid after the order was cancelled or expired | Payment `REFUND_PENDING`, admins are alerted |

Commands:

```bash
docker compose run --rm payment-consumer python manage.py check_kafka           # is the broker reachable?
docker compose run --rm payment-consumer python manage.py replay_payment_events --help
```

## Refunds

Cancelling a paid Click order sets the payment to `REFUND_PENDING`. Staff return the money in the Click cabinet and then mark it in the admin panel. That action is audited. Volidam does not call Click for refunds, because the contract for it is unknown.
