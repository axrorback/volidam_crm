# API reference

Base URL: `https://<API_DOMAIN>/api/v1/`. The authoritative, always-current contract is the OpenAPI schema served by the backend:

* `GET /api/schema/` (OpenAPI 3 YAML/JSON), `GET /api/docs/` (Swagger UI), `GET /api/redoc/`.

## Conventions

| Topic | Rule |
|---|---|
| Auth | `Authorization: Bearer <access>`; see [authentication.md](authentication.md) |
| Client app | `X-Client-App: customer \| courier \| admin` (informational, never trusted for authorisation) |
| Device | `X-Device-ID: <uuid>` stored with the session |
| Success envelope | `{"success": true, "data": <payload>, "message": "<optional>"}` |
| Error envelope | `{"success": false, "error": {"code": "STRING_CODE", "message": "Human text", "details": {...}}}` |
| Validation errors | `code = "VALIDATION_ERROR"`, `details` = field → list of messages |
| Pagination | `?page=N&page_size=M` → `data = {count, next, previous, results}` |
| Idempotency | `POST /orders/checkout/` requires `Idempotency-Key` (UUID). Same key + same body returns the stored response; same key + different body → `409 IDEMPOTENCY_KEY_REUSED` |
| Throttling | `429 RATE_LIMITED` with `Retry-After`; OTP request/verify are throttled per IP and per phone |
| Money | decimal strings (`"12000.00"`), currency `UZS` |

### Common error codes

| Area | Codes |
|---|---|
| Auth | `NOT_AUTHENTICATED`, `AUTHENTICATION_FAILED`, `INVALID_TOKEN`, `FORBIDDEN`, `FORBIDDEN_ROLE`, `INVALID_CREDENTIALS` |
| OTP / registration | `INVALID_OTP`, `OTP_EXPIRED`, `OTP_ATTEMPTS_EXCEEDED`, `OTP_COOLDOWN`, `OTP_RATE_LIMITED`, `REGISTRATION_EXPIRED`, `ACCOUNT_EXISTS`, `COURIER_NOT_AUTHORIZED`, `WRONG_APPLICATION`, `ACCOUNT_SUSPENDED` |
| Generic | `VALIDATION_ERROR`, `NOT_FOUND`, `CONFLICT`, `RATE_LIMITED`, `INTERNAL_ERROR`, `IDEMPOTENCY_KEY_REQUIRED`, `IDEMPOTENCY_KEY_REUSED`, `REQUEST_IN_PROGRESS` |
| Cart / checkout | `CART_EMPTY`, `CART_INVALID`, `INSUFFICIENT_STOCK`, `PRODUCT_UNAVAILABLE`, `PRODUCT_INACTIVE`, `QUANTITY_LIMIT`, `MIN_ORDER_AMOUNT`, `ADDRESS_NOT_CONFIRMED`, `ADDRESS_NOT_FOUND`, `INVALID_PAYMENT_METHOD` |
| Orders | `INVALID_STATUS_TRANSITION`, `INVALID_ORDER_STATE`, `NOT_CANCELLABLE`, `CANCELLATION_NOT_ALLOWED`, `ORDER_ALREADY_ASSIGNED` |
| Payments | `CLICK_NOT_CONFIGURED`, `CLICK_UNAVAILABLE`, `ORDER_NOT_PAYABLE`, `PAYMENT_NOT_PAYABLE`, `AMOUNT_MISMATCH`, `NOT_CASH_ORDER`, `NOT_CLICK_ORDER`, `NOT_REFUNDABLE` |
| Courier / dispatch | `COURIER_OFFLINE`, `COURIER_AT_CAPACITY`, `OFFER_EXPIRED`, `OFFER_NOT_AVAILABLE`, `NO_PENDING_ASSIGNMENT`, `LOCATION_STALE`, `LOCATION_LOW_ACCURACY`, `LOCATION_REJECTED`, `LOCATION_RATE_LIMITED` |
| Delivery proof | `CAMERA_REQUIRED`, `PHOTO_STALE`, `DUPLICATE_PHOTO`, `INVALID_LOCATION`, `CASH_NOT_CONFIRMED`, `PAYMENT_NOT_CONFIRMED`, `REVIEW_PENDING`, `NOT_PENDING_REVIEW` |
| Support | `CONVERSATION_CLOSED`, `EMPTY_MESSAGE`, `TOO_MANY_OPEN_CHATS`, `NOT_RESOLVED` |

## Health

| Method | Path | Description |
|---|---|---|
| GET | `/health/live/` | Process is up (no dependencies checked) |
| GET | `/health/ready/` | DB + Redis checks; details only with `X-Health-Token` |

## Endpoints

Generated from the OpenAPI schema (156 operations). Paths under `/api/v1/admin/` require a staff role; operators can only reach support, orders (read) and customer (read) endpoints.

### addresses

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/addresses/` |  |
| POST | `/api/v1/addresses/` |  |
| GET | `/api/v1/addresses/{id}/` |  |
| PUT | `/api/v1/addresses/{id}/` |  |
| PATCH | `/api/v1/addresses/{id}/` |  |
| DELETE | `/api/v1/addresses/{id}/` |  |
| POST | `/api/v1/addresses/{id}/set-default/` |  |
| GET | `/api/v1/addresses/reverse-geocode/` |  |

### admin-analytics

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/admin/analytics/{report}/` |  |

### admin-audit

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/admin/audit-logs/` |  |

### admin-catalog

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/admin/categories/` |  |
| POST | `/api/v1/admin/categories/` |  |
| GET | `/api/v1/admin/categories/{id}/` |  |
| PUT | `/api/v1/admin/categories/{id}/` |  |
| PATCH | `/api/v1/admin/categories/{id}/` |  |
| DELETE | `/api/v1/admin/categories/{id}/` |  |
| GET | `/api/v1/admin/products/` |  |
| POST | `/api/v1/admin/products/` |  |
| GET | `/api/v1/admin/products/{id}/` |  |
| PUT | `/api/v1/admin/products/{id}/` |  |
| PATCH | `/api/v1/admin/products/{id}/` |  |
| DELETE | `/api/v1/admin/products/{id}/` |  |
| POST | `/api/v1/admin/products/{id}/images/` |  |
| DELETE | `/api/v1/admin/products/{id}/images/{image_id}/` |  |

### admin-couriers

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/admin/couriers/` |  |
| POST | `/api/v1/admin/couriers/` |  |
| GET | `/api/v1/admin/couriers/{user_id}/` |  |
| PUT | `/api/v1/admin/couriers/{user_id}/` |  |
| PATCH | `/api/v1/admin/couriers/{user_id}/` |  |
| POST | `/api/v1/admin/couriers/{user_id}/activate/` |  |
| POST | `/api/v1/admin/couriers/{user_id}/authorize/` |  |
| POST | `/api/v1/admin/couriers/{user_id}/deactivate/` |  |
| GET | `/api/v1/admin/couriers/{user_id}/deliveries/` |  |
| POST | `/api/v1/admin/couriers/{user_id}/revoke/` |  |
| GET | `/api/v1/admin/couriers/{user_id}/shifts/` |  |
| GET | `/api/v1/admin/couriers/{user_id}/statistics/` |  |
| GET | `/api/v1/admin/couriers/{user_id}/track/` | Recent location history (only while retained by policy). |

### admin-customers

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/admin/customers/` | Operators can look customers up (support); only admins can suspend. |
| GET | `/api/v1/admin/customers/balance-summary/` | Total debt and total overpayment. |
| GET | `/api/v1/admin/customers/{id}/` | Operators can look customers up (support); only admins can suspend. |
| GET | `/api/v1/admin/customers/{id}/balance-entries/` | What changed the customer's balance. |
| POST | `/api/v1/admin/customers/{id}/balance-entries/` | Record money that changed hands outside an order, such as a debt paid by card. |
| GET | `/api/v1/admin/customers/{id}/orders/` | Operators can look customers up (support); only admins can suspend. |
| POST | `/api/v1/admin/customers/{id}/reactivate/` | Operators can look customers up (support); only admins can suspend. |
| POST | `/api/v1/admin/customers/{id}/suspend/` | Operators can look customers up (support); only admins can suspend. |

### admin-delivery

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/admin/delivery-proofs/` |  |
| GET | `/api/v1/admin/delivery-proofs/{id}/` |  |
| GET | `/api/v1/admin/delivery-proofs/{id}/photo/` |  |
| POST | `/api/v1/admin/delivery-proofs/{id}/review/` |  |

### admin-inventory

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/admin/stocks/` |  |
| PUT | `/api/v1/admin/stocks/{id}/` |  |
| PATCH | `/api/v1/admin/stocks/{id}/` |  |
| GET | `/api/v1/admin/stocks/movements/` |  |
| POST | `/api/v1/admin/stocks/operation/` |  |
| GET | `/api/v1/admin/warehouses/` |  |
| POST | `/api/v1/admin/warehouses/` |  |
| GET | `/api/v1/admin/warehouses/{id}/` |  |
| PUT | `/api/v1/admin/warehouses/{id}/` |  |
| PATCH | `/api/v1/admin/warehouses/{id}/` |  |
| DELETE | `/api/v1/admin/warehouses/{id}/` |  |

### admin-live

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/admin/live/` |  |

### admin-marketing

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/admin/advertisements/` |  |
| POST | `/api/v1/admin/advertisements/` |  |
| GET | `/api/v1/admin/advertisements/{id}/` |  |
| PUT | `/api/v1/admin/advertisements/{id}/` |  |
| PATCH | `/api/v1/admin/advertisements/{id}/` |  |
| DELETE | `/api/v1/admin/advertisements/{id}/` |  |
| GET | `/api/v1/admin/broadcasts/` |  |
| POST | `/api/v1/admin/broadcasts/` |  |
| GET | `/api/v1/admin/broadcasts/{id}/` |  |
| POST | `/api/v1/admin/broadcasts/{id}/cancel/` |  |
| POST | `/api/v1/admin/broadcasts/{id}/send/` | Send now, or schedule if ``scheduled_at`` is in the future. Runs in Celery. |
| GET | `/api/v1/admin/broadcasts/audience-count/` |  |

### admin-operators

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/admin/staff/` |  |
| POST | `/api/v1/admin/staff/` |  |
| POST | `/api/v1/admin/staff/{id}/activate/` |  |
| POST | `/api/v1/admin/staff/{id}/deactivate/` |  |

### admin-orders

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/admin/orders/` |  |
| GET | `/api/v1/admin/orders/{id}/` |  |
| POST | `/api/v1/admin/orders/{id}/assign/` |  |
| POST | `/api/v1/admin/orders/{id}/cancel/` |  |
| POST | `/api/v1/admin/orders/{id}/status/` |  |

### admin-payments

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/admin/payments/` |  |
| GET | `/api/v1/admin/payments/{id}/` |  |

### admin-settings

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/admin/settings/` |  |
| PATCH | `/api/v1/admin/settings/` |  |

### auth

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/auth/logout/` |  |
| GET | `/api/v1/auth/me/` |  |
| PATCH | `/api/v1/auth/me/` |  |
| POST | `/api/v1/auth/otp/request/` |  |
| POST | `/api/v1/auth/otp/verify/` |  |
| POST | `/api/v1/auth/password/change/` | Password change for staff accounts (OTP-only users have no password). |
| POST | `/api/v1/auth/refresh/` | Takes a refresh type JSON web token and returns an access type JSON web |
| POST | `/api/v1/auth/register/` |  |
| GET | `/api/v1/auth/sessions/` |  |
| POST | `/api/v1/auth/staff/login/` | Password login for OPERATOR / ADMIN / SUPERADMIN (admin web dashboard). |

### cart

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/cart/` |  |
| DELETE | `/api/v1/cart/clear/` |  |
| POST | `/api/v1/cart/items/` |  |
| PATCH | `/api/v1/cart/items/{item_id}/` |  |
| DELETE | `/api/v1/cart/items/{item_id}/` |  |

### catalog

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/catalog/banners/` |  |
| POST | `/api/v1/catalog/banners/{banner_id}/click/` |  |
| GET | `/api/v1/catalog/categories/` |  |
| GET | `/api/v1/catalog/featured/` |  |
| GET | `/api/v1/catalog/home/` | Everything the marketplace home screen needs in one round trip. |
| GET | `/api/v1/catalog/products/` | Purchasable products. Inactive products/categories are never listed. |
| GET | `/api/v1/catalog/products/{id}/` | Purchasable products. Inactive products/categories are never listed. |

### courier

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/courier/banners/` |  |
| POST | `/api/v1/courier/location/` | REST fallback for location updates (the WebSocket is preferred). |
| GET | `/api/v1/courier/offers/` |  |
| POST | `/api/v1/courier/offers/{id}/accept/` |  |
| POST | `/api/v1/courier/offers/{id}/reject/` |  |
| POST | `/api/v1/courier/offline/` |  |
| POST | `/api/v1/courier/online/` |  |
| GET | `/api/v1/courier/orders/` |  |
| GET | `/api/v1/courier/orders/{id}/` |  |
| POST | `/api/v1/courier/orders/{id}/accept/` |  |
| POST | `/api/v1/courier/orders/{id}/cash-collected/` |  |
| POST | `/api/v1/courier/orders/{id}/complete/` |  |
| POST | `/api/v1/courier/orders/{id}/fail/` |  |
| POST | `/api/v1/courier/orders/{id}/pickup/` |  |
| POST | `/api/v1/courier/orders/{id}/reject/` |  |
| POST | `/api/v1/courier/orders/{id}/release/` |  |
| POST | `/api/v1/courier/orders/{id}/start/` |  |
| GET | `/api/v1/courier/profile/` |  |
| GET | `/api/v1/courier/shift/` |  |
| GET | `/api/v1/courier/statistics/` |  |

### customers

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/customers/me/` |  |
| PATCH | `/api/v1/customers/me/` |  |

### notifications

| Method | Path | Description |
|---|---|---|
| DELETE | `/api/v1/devices/{device_id}/` |  |
| POST | `/api/v1/devices/register/` | Register or refresh an FCM token. A token moves to the current user if |
| GET | `/api/v1/notifications/` |  |
| PATCH | `/api/v1/notifications/{id}/read/` |  |
| POST | `/api/v1/notifications/read-all/` |  |
| GET | `/api/v1/notifications/unread-count/` |  |

### orders

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/orders/` |  |
| GET | `/api/v1/orders/{id}/` |  |
| POST | `/api/v1/orders/{id}/cancel/` |  |
| GET | `/api/v1/orders/{id}/tracking/` | GET /orders/{id}/tracking/ for the order owner or staff. |
| POST | `/api/v1/orders/checkout/` | Requires an `Idempotency-Key` header. |
| POST | `/api/v1/orders/checkout/preview/` |  |

### payments

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/payments/{payment_id}/` |  |
| POST | `/api/v1/payments/{payment_id}/refund/` |  |
| POST | `/api/v1/payments/click/initialize/` |  |

### support

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/support/conversations/` | Customer/courier side of the support chat. |
| POST | `/api/v1/support/conversations/` | Customer/courier side of the support chat. |
| GET | `/api/v1/support/conversations/{id}/` | Customer/courier side of the support chat. |
| POST | `/api/v1/support/conversations/{id}/messages/` | Customer/courier side of the support chat. |
| POST | `/api/v1/support/conversations/{id}/rate/` | Customer/courier side of the support chat. |
| GET | `/api/v1/support/messages/{message_id}/attachment/` | Streams a private chat attachment to a participant. |

### support-operator

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/support/operator/conversations/` | Operator dashboard API (OPERATOR, ADMIN, SUPERADMIN). |
| GET | `/api/v1/support/operator/conversations/{id}/` | Operator dashboard API (OPERATOR, ADMIN, SUPERADMIN). |
| POST | `/api/v1/support/operator/conversations/{id}/assign/` | Operator dashboard API (OPERATOR, ADMIN, SUPERADMIN). |
| POST | `/api/v1/support/operator/conversations/{id}/messages/` | Operator dashboard API (OPERATOR, ADMIN, SUPERADMIN). |
| POST | `/api/v1/support/operator/conversations/{id}/status/` | Operator dashboard API (OPERATOR, ADMIN, SUPERADMIN). |
| GET | `/api/v1/support/operator/conversations/stats/` | Operator dashboard API (OPERATOR, ADMIN, SUPERADMIN). |

## Telegram

The bot endpoints need the bot's `X-Bot-Secret` and the `X-Telegram-User` header. Caddy removes both headers from public requests, so they work only inside the Docker network. With these headers a linked user can call every other endpoint under their normal permissions.

| Method | Path | Notes |
|---|---|---|
| GET | `/api/v1/bot/session/` | Is this Telegram user linked? |
| POST | `/api/v1/bot/otp/request/` | Send an SMS code |
| POST | `/api/v1/bot/otp/verify/` | Check the code and link the account |
| POST | `/api/v1/bot/register/` | Finish signup. Customer bot only |
| POST | `/api/v1/auth/telegram/` | Public. Signed Mini App `init_data` → JWT |

## Added for the Mini App

| Method | Path | Notes |
|---|---|---|
| GET | `/api/v1/config/` | Public. Fees, limits, usable payment methods, support phone |
| PUT | `/api/v1/cart/products/{product_id}/` | Set the quantity (0 removes). Safe to repeat |
| POST | `/api/v1/orders/{id}/rating/` | 1 to 5 stars and an optional comment, delivered orders only |
| GET | `/api/v1/admin/ratings/` | Admin list, filter by `stars` and `courier` |
