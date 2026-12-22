# Notification system

Three channels, each honest about delivery:

| Channel | Used for | Guarantee |
|---|---|---|
| In-app (`Notification` table + `notification.new` WebSocket) | Order/payment updates, admin alerts, broadcasts | Persisted; listed at `GET /notifications/`, `POST /notifications/{id}/read/`, `read-all` |
| Push (FCM via `firebase-admin`) | Same events when the app is in background; courier offers | Best effort; every attempt recorded in `PushLog` with provider result |
| WebSocket | Live screens | Only while connected; clients refetch after reconnect |

Code: `backend/apps/notifications/` (`services.py`, `push.py`, `tasks.py`), triggered mainly by the `notifications` Kafka consumer ([kafka-events.md](kafka-events.md)).

## Push providers

`PUSH_BACKEND`:

* `apps.notifications.push.FirebasePushProvider` — production. Needs `FIREBASE_CREDENTIALS_FILE` (service-account JSON mounted from `./secrets/firebase.json`). Sends with `messaging.send_each` in chunks of 500, Android high priority, APNs default sound. Tokens rejected as unregistered/invalid are deactivated automatically.
* `apps.notifications.push.LoggingPushProvider` — default when Firebase is not configured. It **reports every push as failed** (`push_not_configured`); it never pretends delivery.
* `InMemoryPushProvider` — tests only.

## Devices

Apps call `POST /devices/register/` after login and whenever FCM rotates the token (`{token, platform, app, device_id}`); `DELETE /devices/{id}/` on logout. One token belongs to one user; re-registering moves it.

Mobile setup: Android `google-services.json`, iOS `GoogleService-Info.plist` + APNs key in the Firebase console + Push Notifications / Background Modes capabilities. These files are **not** in the repository (see [mobile-development.md](mobile-development.md)).

## What triggers what

| Event | Recipient | In-app | Push |
|---|---|---|---|
| `order.status_changed` | customer | ✓ | ✓ |
| `payment.succeeded` / `payment.failed` | customer | ✓ | ✓ |
| `courier.assigned` | customer | ✓ | ✓ |
| New offer (`offer.new`) | courier | — (WebSocket) | ✓ transient (`push_only`) |
| `delivery.location_mismatch`, `order.failed_delivery`, no courier found, inactive courier | admins | ✓ (deduplicated for 10 min) | ✓ |
| New support message | requester / operators | WebSocket | ✓ to the requester when offline |

## Broadcasts (marketing)

Admin → Marketing → Broadcasts: title, body, optional image and deep-link data, audience `CUSTOMERS | COURIERS | EVERYONE | SELECTED`, send now or schedule. `audience-count` previews recipients. `send_due_broadcasts` runs every 30 s; status `DRAFT → SCHEDULED → SENDING → SENT/FAILED`, with success/failure counts from real provider results.
