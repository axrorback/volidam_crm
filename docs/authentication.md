# Authentication

## Roles

| Role | App | Login |
|---|---|---|
| `CUSTOMER` | Customer app | Phone + SMS OTP; self-registration |
| `COURIER` | Courier app | Phone + SMS OTP; only numbers an admin created **and** authorised (`CourierProfile.is_authorized`) |
| `OPERATOR` | Admin dashboard (support) | Phone + password (`/auth/staff/login/`) |
| `ADMIN`, `SUPERADMIN` | Admin dashboard | Phone + password |

Roles are stored only on the server. The client never sends a role; every permission check reads `request.user.role`. Staff accounts are created with:

```bash
docker compose exec backend python manage.py create_staff --phone +998901234567 --name "Ism Familiya" --role ADMIN
# password prompted interactively (or VOLIDAM_STAFF_PASSWORD env for automation)
```

## Telegram

Both bots verify the phone with the same OTP flow and then link the Telegram ID to the user (`TelegramAccount`). A courier account must already exist: only an admin creates couriers. The Mini App sends Telegram's signed `initData`; the server checks the signature and its age and returns the normal JWT pair.

## OTP flow

```mermaid
sequenceDiagram
  participant App
  participant API
  participant SMS as Eskiz SMS
  App->>API: POST /auth/otp/request/ {phone, app}
  API->>API: cooldown + hourly limit, create OTPChallenge (code stored as HMAC)
  API-->>SMS: send code (only if the phone is eligible for this app)
  API-->>App: {challenge_id, expires_in, resend_in}
  App->>API: POST /auth/otp/verify/ {phone, code, app, device_id, platform}
  alt existing user
    API-->>App: {status: authenticated, access, refresh, user}
  else new customer
    API-->>App: {status: registration_required, registration_token}
    App->>API: POST /auth/register/ {registration_token, full_name, address}
    API-->>App: 201 {status: authenticated, access, refresh, user}
  end
```

* **Anti-enumeration**: `otp/request` answers the same way whether or not the phone is a customer or authorised courier. For an ineligible courier number no SMS is sent, and `verify` returns `COURIER_NOT_AUTHORIZED`.
* Code length, TTL, attempts, cooldown and hourly limits come from `OTP_*` env vars. Codes are never logged; `SMSLog` stores a masked phone only.
* `OTP_TEST_NUMBERS` (`+998900000001:123456,...`) gives fixed codes for app-store reviewers; no SMS is sent for them. Keep empty in normal production.
* The registration token is single-use and short-lived; registration also creates the default address.

## Tokens and sessions

* SimpleJWT, HS256, signing key `JWT_SIGNING_KEY`. Access 15 min, refresh 30 days (configurable).
* Each login creates a `UserSession` (device id, platform, app, IP, user agent). Tokens carry `sid` (session id) and `role`.
* `POST /auth/refresh/` rotates the refresh token and blacklists the old one. **Reuse detection**: presenting an already-rotated refresh token revokes the whole session (stolen-token signal).
* Every authenticated request checks that the session is not revoked (`SessionAwareJWTAuthentication`), so logout/revocation is effective immediately even for unexpired access tokens.
* `POST /auth/logout/` revokes the current session; `GET /auth/sessions/` lists active sessions.
* Suspending a user or revoking a courier revokes their sessions and closes their WebSockets on next check.

## Client storage

| Client | Access token | Refresh token |
|---|---|---|
| Customer / courier app | Memory only | iOS Keychain / Android Keystore via `react-native-keychain` (`AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY`) |
| Admin dashboard | Memory only | `sessionStorage` (cleared when the tab closes) |

All clients use a **single-flight refresh**: concurrent 401s wait for one refresh call, then retry once. A failed refresh logs the user out.

## WebSocket authentication

`wss://<API_DOMAIN>/ws/...?token=<access>` (or subprotocol `bearer.<access>`). Close codes: `4401` token invalid/expired (client refreshes and reconnects), `4403` forbidden (do not retry), `4429` rate limited. Caddy strips the `token` query parameter from access logs.

## Staff login hardening

* Throttled (`THROTTLE_ADMIN_LOGIN`), failed attempts are audited (`auth.staff_login_failed`, phone suffix only).
* Django password validators apply; `POST /auth/password/change/` for staff only.
