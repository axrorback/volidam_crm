# WebSocket events

Django Channels over Redis. Connect with `wss://<API_DOMAIN>/ws/<path>?token=<access JWT>`.

## Frames

Server → client: `{"type": "<event>", "payload": {...}}`. Client → server: `{"type": "<command>", ...fields}`.

Every endpoint supports `{"type": "ping"}` → `{"type": "pong", "payload": {"ts": …}}`. Clients send a ping every 25 s and reconnect with exponential backoff + jitter. Messages are rate-limited per connection (30 per 10 s; 20 for couriers); exceeding it sends `error RATE_LIMITED` and closes with `4429`.

| Close code | Meaning | Client action |
|---|---|---|
| 4401 | Missing/expired token | Refresh access token, reconnect |
| 4403 | Wrong role / not allowed for this resource | Stop |
| 4429 | Rate limited | Back off |

Events are sent **after the DB transaction commits**, so a client never sees a state that was rolled back. After reconnecting, clients refetch via REST (or send `sync`) because events during the gap are not replayed.

## Endpoints

| Path | Who | Groups joined |
|---|---|---|
| `/ws/notifications/` | any authenticated user | `user.<id>` |
| `/ws/courier/` | `COURIER` (authorised) | `courier.<id>`, `user.<id>` |
| `/ws/orders/<order_id>/tracking/` | order owner, assigned courier, staff | `order.<id>` |
| `/ws/admin/live/` | `ADMIN`, `SUPERADMIN` | `admin.live`, `user.<id>` |
| `/ws/support/operator/` | `OPERATOR`, `ADMIN`, `SUPERADMIN` | `support.operators`, `user.<id>` |
| `/ws/support/<conversation_id>/` | conversation requester or staff | `support.<id>` |

## Events by channel

### `/ws/notifications/`
* `notification.new` — `{id, type, title, body, data, created_at}`
* `order.status` — status change of the user's own orders

### `/ws/courier/`
On connect: `offers.snapshot {offers: [...]}`.

| Server event | Payload |
|---|---|
| `offer.new` / `offer.batch` | `{offer_id, kind, is_batch, order_count, title, orders: [{order_id, order_number, sequence, address, latitude, longitude, total_amount, payment_method, payment_status, volume_liters, item_count}], distance_m, route_km, estimated_minutes, expires_at, status}` |
| `offer.expired`, `offer.withdrawn` | `{offer_id}` (someone else accepted, order cancelled, timeout) |
| `order.status` | status changes of the courier's orders (e.g. admin moves it) |
| `order.unassigned`, `order.cancelled` | admin reassigned / order cancelled |
| `delivery.proof_rejected` | admin rejected the proof; courier must redo |

Client command `location.update`:
```json
{"type": "location.update", "latitude": 41.31, "longitude": 69.24, "accuracy": 12, "speed": 4.2, "heading": 180, "timestamp": "2026-12-20T10:00:00Z"}
```
→ `location.ack {recorded_at}` or `error {code}` (`LOCATION_LOW_ACCURACY`, `LOCATION_STALE`, `LOCATION_RATE_LIMITED`, `COURIER_OFFLINE`, `INVALID_LOCATION`). The same rules apply to the REST fallback `POST /courier/location/`.

### `/ws/orders/<id>/tracking/`
* On connect / on `{"type": "sync"}`: `tracking.snapshot {order_id, order_number, status, payment_status, destination, courier {id, full_name, phone?, location?}, timeline, history, is_active}` — courier phone and location are included only while the courier is actively handling the order
* `order.status`, `payment.succeeded`, `courier.location {latitude, longitude, heading, recorded_at}` (only while the order is with a courier)

### `/ws/admin/live/`
* On connect: `live.snapshot {online couriers with positions, active orders, alerts}`
* `courier.location`, `courier.online`, `courier.offline`, `order.created`, `order.status`, `payment.succeeded`, `delivery.discrepancy`, `admin.alert` (no courier found, courier inactive, …)

### Support
`/ws/support/operator/` — `support.conversation` (new or updated conversation: status, assignee, unread counts, preview) to all operators.

`/ws/support/<id>/`:

| Direction | Type | Fields |
|---|---|---|
| client → | `message.send` | `body`, `client_id` (UUID for de-duplication/optimistic UI) |
| ← server | `message.ack` | the stored message (to the sender) |
| ← server | `support.message` | `{id, conversation_id, sender_id, sender_role, sender_name, kind, body, has_attachment, client_id, created_at}` |
| client → | `typing` | — |
| ← server | `support.typing` | `{user_id, role, name}` |
| client → | `read` | marks messages read for this side |
| ← server | `support.read` | `{conversation_id, reader_role: OPERATOR \| REQUESTER}` |

Images are uploaded with REST (`POST /support/conversations/<id>/messages/` multipart) and arrive as `support.message` with `kind = IMAGE`; attachments are served only through the authorised `GET /support/messages/<id>/attachment/`.
