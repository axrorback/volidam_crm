# Payment integration

Two methods: **cash** and **Click**. Only the server decides whether an order is paid. A redirect, a return page or the Mini App never marks an order as paid.

## Cash

1. The order is created as `CONFIRMED` with `payment_status = UNPAID`.
2. At handover the courier enters the cash really taken and completes the order: `POST /courier/orders/{id}/complete/` with `cash_amount`. The payment becomes `PAID` with that `collected_amount`.
3. A cash order cannot be completed without an amount. Zero is allowed.

### Debts and overpayments

An order's price never changes. When the cash differs from it, the difference becomes a `BalanceEntry` at the moment of delivery. The sum of a customer's entries is the balance: negative is a debt, positive is money paid in advance. Code: `backend/apps/payments/balance.py`.

| Situation | What happens |
|---|---|
| Order 27 000, courier took 24 000 | Balance −3 000 |
| Next order 27 000 | The courier is told to take 30 000. If they do, the balance is 0 |
| Order 27 000, courier took 29 000 | Balance +2 000, the next order asks for 2 000 less |
| Cash taken, then the delivery failed | No entry. All of the cash is refunded |
| Delivered order refunded | At most the order total is returned, and its unpaid part is no longer owed. Any extra stays on the balance |
| Paid outside an order | An administrator records it on the customer's page; the customer is notified |

Couriers' cash totals use the money really taken; sales reports use order totals. A Click order never changes the balance: the courier sees the debt but cannot take cash for that order.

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
