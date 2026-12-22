# Deployment

Single-server production deployment with Docker Compose and Caddy (automatic HTTPS). Suitable for launch; see "Scaling" for growth.

## Requirements

* Linux server (Ubuntu 24.04 LTS recommended), 4 vCPU / 8 GB RAM minimum (Kafka + PostGIS), 80 GB SSD.
* Docker Engine 27+ with the Compose plugin.
* Two DNS A/AAAA records pointing to the server: `API_DOMAIN` (e.g. `api.volidam.uz`) and `ADMIN_DOMAIN` (e.g. `admin.volidam.uz`).
* Ports 80 and 443 (TCP) and 443/UDP (HTTP/3) open. Do **not** expose 5432, 6379 or 9092; compose keeps them on the internal network.

## First deployment

```bash
git clone https://github.com/axrorback/volidam.git && cd volidam
cp .env.example .env && chmod 600 .env
# edit .env: domains, ACME email, DJANGO_SECRET_KEY, JWT_SIGNING_KEY, POSTGRES_PASSWORD,
# Eskiz, Click, Firebase, Sentry ... (generate keys with: python3 -c "import secrets;print(secrets.token_urlsafe(64))")
mkdir -p secrets && chmod 700 secrets
cp /path/to/firebase-service-account.json secrets/firebase.json && chmod 600 secrets/firebase.json

docker compose build
docker compose up -d          # migrate runs first (migrations + collectstatic), then the rest
docker compose ps
curl -fsS https://$API_DOMAIN/health/live/

# first super admin (password prompted)
docker compose exec backend python manage.py create_staff --phone +998XXXXXXXXX --name "Ism Familiya" --role SUPERADMIN
```

Then in the admin panel: Settings (delivery fee, thresholds, dispatch), Inventory → warehouses (location!), Products, Couriers (create + authorise).

Click cabinet: set Prepare/Complete URLs (see [click-integration.md](click-integration.md)).

## Updating

```bash
git pull
docker compose build
docker compose up -d          # migrate job runs again before backend/worker start
docker image prune -f
```

Migrations must be backwards compatible with the previous release (add columns nullable first, remove in a later release) because containers restart one by one.

## Services and logs

```bash
docker compose logs -f backend worker beat consumer-notifications
docker compose exec backend python manage.py shell
docker compose restart worker
```

Logs are JSON on stdout (Docker's log driver; configure rotation in `/etc/docker/daemon.json`, e.g. `"log-opts": {"max-size": "50m", "max-file": "5"}`). Caddy access logs drop `Authorization`, `Cookie` and the WebSocket `token` query parameter.

## Monitoring

* `GET /health/live/` (process), `GET /health/ready/` (DB, Redis; details with `X-Health-Token`). Point an external uptime monitor at both.
* Set `SENTRY_DSN` for error tracking (PII off, tokens scrubbed).
* Watch: outbox backlog (`events_outboxevent` rows with status PENDING/FAILED), DLQ rows, Celery queue length, disk usage of volumes.

## Scaling

* `backend` is stateless: run several replicas (`docker compose up -d --scale backend=3`; Caddy load-balances via the service name) — Channels uses Redis, so WebSocket groups work across replicas.
* `worker` scales horizontally; `beat` must stay at **one** instance.
* Move PostgreSQL to a managed service with PITR, Redis to a managed instance, Kafka to a 3-broker cluster or managed Kafka (raise replication factor), and media to S3-compatible storage: `cd backend && uv add "django-storages[s3]"`, rebuild, then set the `S3_*` vars (public bucket for product images, private bucket/prefix with signed URLs for proofs and attachments). Not tested in this repository yet.

## Mobile release

See [mobile-development.md](mobile-development.md#release-checklist).
