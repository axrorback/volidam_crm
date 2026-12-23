# Security

## Secrets

* No secrets in git. `.env`, `secrets/`, Firebase files, keystores are git-ignored; `.env.example` contains placeholders only.
* Backend reads secrets from environment variables / files mounted read-only at `/run/secrets/volidam`.
* `DJANGO_SECRET_KEY` and `JWT_SIGNING_KEY` are separate; rotating `JWT_SIGNING_KEY` logs everybody out.
* The Mini App contains no secrets. `initData` is verified on the server on every login.
* `X-Bot-Secret` and `X-Telegram-User` are stripped by Caddy, so only the bot containers can use them.

## Authentication and authorisation

* See [authentication.md](authentication.md): OTP stored as HMAC, attempts/cooldown/hourly limits, anti-enumeration, JWT rotation with reuse detection, revocable device sessions.
* Roles exist only server-side. Object-level checks everywhere: customers see only their own orders/addresses/conversations; couriers only orders assigned to them; operators only support data and read-only order/customer data.
* Admin actions (status changes, assignments, refunds, settings, courier authorisation, staff management, proof photo views) are written to `AuditLog` with actor, IP and request id.

## Input and business rules

* The server recalculates prices, discounts, delivery fee, totals and stock at checkout; client values are ignored.
* Order state changes go through a single state machine; payment status changes only through `payment.click` events, courier cash confirmation (any difference from the total goes to the customer's balance) or audited admin actions.
* Checkout is idempotent (`Idempotency-Key`), `payment.click` events and all other consumers are idempotent.
* Uploads: images only, size-limited, re-validated with Pillow; proof photos de-duplicated by SHA-256; private files served only through authorised endpoints.
* Rate limits: OTP request/verify (per IP and per phone), staff login, location updates, WebSocket messages, general anon/user throttles (`THROTTLE_*`).

## Transport and HTTP

* Caddy terminates TLS (Let's Encrypt), HTTP→HTTPS redirect, HSTS (`SECURE_HSTS_SECONDS`), HTTP/3.
* Admin SPA served with a strict Content-Security-Policy, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`.
* CORS limited to `CORS_ALLOWED_ORIGINS`; CSRF trusted origins configured; Django runs with `SECURE_PROXY_SSL_HEADER`.
* Internal services (PostgreSQL, Redis) are not published on host ports.

## Privacy and logging

* Never logged: OTP codes, access/refresh tokens, bot tokens, full card data (Volidam never sees card data — Click handles it). SMS logs store masked phone numbers.
* Courier location: only sent while online; history retained `location_retention_days` (30) then purged; customers see the courier location only while their order is with that courier.
* Delivery photos and support attachments live in private storage; viewing a proof photo is audited.

## Operational checklist before launch

- [ ] Strong unique values for `DJANGO_SECRET_KEY`, `JWT_SIGNING_KEY`, `POSTGRES_PASSWORD`, `HEALTH_CHECK_TOKEN`
- [ ] `DJANGO_DEBUG=false` (prod settings enforce it), correct `DJANGO_ALLOWED_HOSTS`
- [ ] `OTP_TEST_NUMBERS` empty (or only reviewer numbers)
- [ ] `check_kafka` passes from the `payment-consumer` container over Tailscale
- [ ] One real Click payment of a small amount verified end to end
- [ ] Firebase service account with minimal roles (FCM only)
- [ ] Server firewall: only 22 (restricted), 80, 443 open; SSH key auth only
- [ ] Off-site encrypted backups + restore drill ([backup-restore.md](backup-restore.md))
- [ ] Sentry configured, uptime monitor on `/health/ready/`
- [ ] Superadmin accounts limited to named people; operators created per person (no shared accounts)

## Reporting

Report vulnerabilities privately to the repository owner; do not open public issues for security problems.
