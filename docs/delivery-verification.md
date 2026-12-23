# Delivery verification

A delivery ends with one request that carries the cash taken, an optional note about the customer and, when the settings ask for them, a photo and a GPS position. Code: `backend/apps/delivery/services.py`.

Photo and GPS checks are **off by default** (the owner's decision, 2026-12-23). An administrator can switch each on in Settings: `delivery_photo_required`, `delivery_location_required`. While the location check is off, a position is ignored, the result is `NOT_CHECKED` and nothing is flagged or sent for review.

## Courier flow

1. `pickup` (order `ACCEPTED → PICKED_UP`), `start` (`→ ON_THE_WAY`).
2. `POST /courier/orders/{id}/complete/`: `cash_amount` for unpaid cash orders, optional `note` and `photo`, plus `latitude`, `longitude`, `accuracy` when the location check is on. Cash and delivery are saved in one transaction.

`cash_amount` may differ from the order total; see [payment-integration.md](payment-integration.md#debts-and-overpayments). `cash-collected` still exists for recording cash separately before completion.

## Notes about a customer

The note is stored on the delivery (`DeliveryProof.courier_note`). The three newest notes from earlier deliveries are shown to whichever courier handles the customer's next order, and administrators see them on the order and the customer. Customers never see them.

## Server checks

| Check | Failure |
|---|---|
| `capture_source` is `camera` or `telegram` | `CAMERA_REQUIRED` |
| `captured_at` not in the future (> 60 s) and not older than `delivery_photo_max_age_seconds` (600 s) | `PHOTO_STALE` |
| Photo present, if required | `PHOTO_REQUIRED` |
| Coordinates present and valid, if required | `LOCATION_REQUIRED` / `INVALID_LOCATION` |
| Order belongs to this courier and is `ON_THE_WAY` | `404` / `INVALID_ORDER_STATE` |
| Payment `PAID` | `CASH_NOT_CONFIRMED` / `PAYMENT_NOT_CONFIRMED` |
| Not already awaiting review | `REVIEW_PENDING` |
| Photo SHA-256 never used before | `DUPLICATE_PHOTO` |
| Image type and size (`MAX_IMAGE_UPLOAD_BYTES`) | `VALIDATION_ERROR` |

`capture_source` and `captured_at` come from the client, so they are only a deterrent; the hash, server-side timing and distance classification are the real controls, and every proof is reviewable by admins.

## Distance classification

Only while `delivery_location_required` is on.

```
distance  = haversine(courier fix, order delivery point)
effective = max(0, distance − accuracy)
```

| Result | Rule (defaults) | Effect |
|---|---|---|
| `VERIFIED` | effective ≤ `delivery_normal_threshold_m` (100 m) | Delivered |
| `LOW_ACCURACY` | accuracy > `delivery_poor_accuracy_m` (75 m) and effective ≤ warning threshold | Delivered, order flagged |
| `WARNING` | effective ≤ `delivery_warning_threshold_m` (300 m) | Delivered, order flagged, admins alerted |
| `CRITICAL` | beyond warning threshold | If `delivery_critical_requires_review` (default on): order stays `ON_THE_WAY` with `delivery_review = PENDING` until an admin decides; otherwise delivered and flagged |

`LOW_ACCURACY`, `WARNING` and `CRITICAL` emit `delivery.location_mismatch` (domain event), `delivery.discrepancy` (admin live WebSocket) and an audit entry.

## Admin review

Admin → Delivery proofs: photo (served through an authenticated endpoint from private storage, every view audited as `delivery.proof_photo_viewed`), map with expected vs. captured point, distance, accuracy, device info.

* **Approve** → order `DELIVERED`.
* **Reject** → courier gets `delivery.proof_rejected` and must capture a new proof (or report a failed delivery).

## Failed delivery

`POST /courier/orders/{id}/fail/` with a reason (`CUSTOMER_NOT_FOUND`, `CUSTOMER_NO_ANSWER`, `CUSTOMER_REFUSED`, `ADDRESS_INCORRECT`, `OTHER`) and note → `FAILED_DELIVERY`, admins notified; staff then marks it `RETURNED`: picked-up stock is returned to the warehouse (inventory `RETURN` movement) and a paid order goes to refund handling.

## Privacy

Proof photos and support attachments are stored under `PRIVATE_MEDIA_ROOT` (not served by Caddy). Courier location history is kept for `location_retention_days` (30) and purged hourly.
