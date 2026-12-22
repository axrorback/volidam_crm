# Architecture

Volidam is a water-delivery marketplace for Uzbekistan. One company sells bottled water; customers order from a mobile app, couriers deliver, administrators and support operators work in a web dashboard.

## Components

```mermaid
flowchart LR
  subgraph Clients
    CA[Customer app<br/>React Native]
    KA[Courier app<br/>React Native]
    AD[Admin + operator dashboard<br/>React + Vite]
  end
  CA & KA & AD -->|HTTPS REST /api/v1| CADDY[Caddy<br/>TLS, static, SPA]
  CA & KA & AD -->|WSS /ws/*| CADDY
  CADDY --> API[Django ASGI<br/>Daphne: DRF + Channels]
  API --> PG[(PostgreSQL + PostGIS)]
  API --> R[(Redis<br/>cache, channel layer, broker)]
  API -->|outbox rows| PG
  BEAT[Celery beat] --> R
  W[Celery worker] --> PG & R
  W -->|relay outbox| K[(Kafka)]
  K --> CN[consumer-notifications]
  K --> CAU[consumer-audit]
  CN --> FCM[Firebase Cloud Messaging]
  API --> SMS[Eskiz SMS]
  CLICK[Click SHOP-API] -->|prepare / complete| CADDY
  W -->|Merchant API refund| CLICK
```

| Service (compose) | Responsibility |
|---|---|
| `backend` | Daphne serving Django (REST + WebSocket). Stateless, horizontally scalable. |
| `worker` | Celery: outbox relay, dispatch runs, push delivery, refunds, broadcasts. |
| `beat` | Periodic tasks (see below). Run exactly one instance. |
| `consumer-notifications`, `consumer-audit` | `manage.py run_kafka_consumer --consumer <group>`; idempotent Kafka consumers. |
| `db` | PostgreSQL 17 + PostGIS 3.5. |
| `redis` | Cache, Channels layer, Celery broker, throttling counters. |
| `kafka` | Apache Kafka 4 in KRaft mode (single node in compose). |
| `caddy` | TLS (Let's Encrypt), reverse proxy, serves admin SPA, static and public media. |

## Backend layout (`backend/apps`)

| App | Purpose |
|---|---|
| `common` | Base models, `SystemSettings` singleton, envelope renderer, exception handler, idempotency, realtime helpers, health checks |
| `accounts` | Custom `User` (phone login, roles CUSTOMER/COURIER/OPERATOR/ADMIN/SUPERADMIN), `create_staff` command |
| `authentication` | OTP, registration token, JWT with device sessions, staff password login, SMS providers |
| `customers`, `addresses` | Customer profile, PostGIS addresses, reverse geocoding |
| `catalog`, `inventory`, `cart` | Products/categories/images, warehouses + stock movements, server-side cart |
| `orders` | Checkout, order state machine, status history |
| `payments` | Click SHOP-API, cash collection, refunds |
| `couriers`, `dispatch`, `delivery`, `tracking` | Courier profile/shift/location, offer engine with batching, proof of delivery, WebSocket consumers |
| `notifications` | In-app notifications, FCM devices, push log, broadcasts |
| `advertisements` | Home banners with targeting |
| `support` | Real-time support chat (customers/couriers ↔ operators) |
| `analytics`, `audit`, `adminpanel` | Reports and exports, audit log, admin REST API |
| `events` | Transactional outbox, Kafka relay, consumer registry, DLQ |

Business logic lives in `services.py` modules; views are thin. Every state change that other parts of the system care about writes an `OutboxEvent` in the same database transaction (see [kafka-events.md](kafka-events.md)) and pushes a WebSocket message after commit (see [websocket-events.md](websocket-events.md)).

## Key flows

1. **Login**: OTP via SMS → JWT pair bound to a device session ([authentication.md](authentication.md)).
2. **Checkout**: server-side cart → `POST /orders/checkout/` with `Idempotency-Key`; prices, fees, stock and totals are recalculated on the server and stock is reserved in the same transaction.
3. **Payment**: Cash (courier confirms collection) or Click ([click-integration.md](click-integration.md)). The order becomes `CONFIRMED` only after Click `complete` succeeds (unless `allow_dispatch_before_click_payment`).
4. **Dispatch**: nearby authorised, online, fresh-location couriers receive time-limited offers; the first to accept wins under a row lock ([courier-dispatch.md](courier-dispatch.md)).
5. **Delivery**: pickup → start → in-app camera photo + GPS → server classifies distance ([delivery-verification.md](delivery-verification.md)).
6. **Support**: WebSocket chat between requester and operators ([websocket-events.md](websocket-events.md#support)).

## Periodic tasks (Celery beat)

| Task | Interval |
|---|---|
| `events.publish_outbox` | 2 s |
| `dispatch.dispatch_sweep` (expire offers, retry undispatched orders) | 10 s |
| `orders.expire_unpaid_orders` | 60 s |
| `couriers.check_inactive_couriers` | 60 s |
| `notifications.send_due_broadcasts` | 30 s |
| `couriers.purge_location_history` | 1 h |
| `authentication.cleanup_expired_challenges` | 1 h |

## API conventions

* Base path `/api/v1/`, OpenAPI at `/api/schema/`, Swagger UI `/api/docs/`.
* Success: `{"success": true, "data": ..., "message": "..."}`; error: `{"success": false, "error": {"code", "message", "details"}}`.
* Pagination: `?page=&page_size=`; data contains `results`, `count`, `next`, `previous`.
* Money is a decimal string in UZS; times are ISO 8601 UTC; coordinates are WGS84 `latitude`/`longitude`.
