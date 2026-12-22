# Payment integration

Two methods: **Cash** and **Click**. The server is the only source of truth for payment status; a mobile success screen or redirect never marks an order paid.

## Statuses

`Order.payment_status` / `Payment.status`: `UNPAID → PENDING → PAID`, or `FAILED` / `CANCELLED`; after payment `REFUND_PENDING → REFUNDED`.

## Cash

1. Order is created `CONFIRMED` with `payment_status = UNPAID`.
2. At handover the courier calls `POST /courier/orders/{id}/cash-collected/` with the amount. The server compares it with `total_amount` (`AMOUNT_MISMATCH` otherwise), marks the payment `PAID`, records a `PaymentEvent`, emits `payment.succeeded`.
3. Delivery completion requires `PAID` (`CASH_NOT_CONFIRMED` otherwise).

## Click

See [click-integration.md](click-integration.md). Summary:

1. Checkout creates the order in `PENDING_PAYMENT` and a `Payment` (`merchant_trans_id`).
2. App calls `POST /payments/click/initialize/` → server returns the Click payment URL built from server-side amount and IDs. The app opens it in the browser/Click app.
3. Click calls **Prepare** then **Complete** on the backend. Signatures, amounts and state are verified; only a successful Complete marks the payment `PAID` and moves the order to `CONFIRMED`.
4. App learns the result from `GET /payments/{id}/`, the order WebSocket (`payment.succeeded`, `order.status`) or push — never from the redirect.
5. Unpaid Click orders expire after `unpaid_order_ttl_minutes` (stock reservation released).

## Refunds

* Cancelling a paid order (customer or admin) moves the payment to `REFUND_PENDING` and enqueues a refund.
* Click: the worker calls the Merchant API reversal endpoint. If the Merchant API is not configured, the payment stays `REFUND_PENDING` with a `refund.awaiting_manual` event — it is **not** marked refunded.
* Admin can also mark a refund as completed manually (e.g. cash returned) via `POST /admin/payments/{id}/refund/` with `manual=true`; the action is audited.

## Security

* Click secret key and merchant credentials exist only on the backend (env vars). Mobile apps never see them.
* Amount, currency and order ownership are computed by the server; client-supplied prices are ignored.
* All callbacks are logged as `ClickTransaction` + `PaymentEvent` rows for reconciliation; duplicate callbacks are idempotent.
