# Delivery verification

Goal: make fake "delivered" marks hard, without blocking honest couriers because of GPS noise. Code: `backend/apps/delivery/services.py`.

## Courier flow

1. `pickup` (order `ACCEPTED → PICKED_UP`), `start` (`→ ON_THE_WAY`).
2. For Cash orders, `cash-collected` with the amount first (`PAID` required before completion).
3. In the app the courier takes a photo with the **in-app camera** (`launchCamera`; the gallery is never offered) and the app reads a fresh GPS fix.
4. `POST /courier/orders/{id}/complete/` (multipart): `photo`, `latitude`, `longitude`, `accuracy`, `captured_at`, `capture_source=camera`, optional `note`, `device_info`.

## Server checks

| Check | Failure |
|---|---|
| `capture_source == "camera"` | `CAMERA_REQUIRED` |
| `captured_at` not in the future (> 60 s) and not older than `delivery_photo_max_age_seconds` (600 s) | `PHOTO_STALE` |
| Valid coordinates | `INVALID_LOCATION` |
| Order belongs to this courier and is `ON_THE_WAY` | `404` / `INVALID_ORDER_STATE` |
| Payment `PAID` | `CASH_NOT_CONFIRMED` / `PAYMENT_NOT_CONFIRMED` |
| Not already awaiting review | `REVIEW_PENDING` |
| Photo SHA-256 never used before | `DUPLICATE_PHOTO` |
| Image type and size (`MAX_IMAGE_UPLOAD_BYTES`) | `VALIDATION_ERROR` |

`capture_source` and `captured_at` come from the client, so they are only a deterrent; the hash, server-side timing and distance classification are the real controls, and every proof is reviewable by admins.

## Distance classification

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

Any non-`VERIFIED` result emits `delivery.location_mismatch` (domain event), `delivery.discrepancy` (admin live WebSocket) and an audit entry.

## Admin review

Admin → Delivery proofs: photo (served through an authenticated endpoint from private storage, every view audited as `delivery.proof_photo_viewed`), map with expected vs. captured point, distance, accuracy, device info.

* **Approve** → order `DELIVERED`.
* **Reject** → courier gets `delivery.proof_rejected` and must capture a new proof (or report a failed delivery).

## Failed delivery

`POST /courier/orders/{id}/fail/` with a reason (`CUSTOMER_NOT_FOUND`, `CUSTOMER_NO_ANSWER`, `CUSTOMER_REFUSED`, `ADDRESS_INCORRECT`, `OTHER`) and note → `FAILED_DELIVERY`, admins notified; staff then marks it `RETURNED`: picked-up stock is returned to the warehouse (inventory `RETURN` movement) and a paid order goes to refund handling.

## Privacy

Proof photos and support attachments are stored under `PRIVATE_MEDIA_ROOT` (not served by Caddy). Courier location history is kept for `location_retention_days` (30) and purged hourly.
