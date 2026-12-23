# Deployment

Single-server production deployment with Docker Compose and Caddy (automatic HTTPS). Suitable for launch; see "Scaling" for growth.

## Requirements

* Linux server (Ubuntu 24.04 LTS recommended), 2 vCPU / 4 GB RAM minimum, 40 GB SSD.
* Docker Engine 27+ with the Compose plugin.
* [Tailscale](https://tailscale.com/download/linux) on the host, joined to the tailnet that holds the Kafka broker.
* Three DNS records pointing to the server: `API_DOMAIN`, `MINI_APP_DOMAIN`, `ADMIN_DOMAIN`.
* Ports 80 and 443 (TCP) and 443/UDP open. Do **not** expose 5432 or 6379.

## First deployment

```bash
git clone https://github.com/axrorback/volidam_crm.git && cd volidam_crm
scripts/make_env.sh           # creates .env and generates the secrets
nano .env                     # fill in what the script lists
mkdir -p secrets && chmod 700 secrets

docker compose build
docker compose run --rm payment-consumer python manage.py check_kafka   # must print OK
docker compose up -d
docker compose ps
curl -fsS https://$API_DOMAIN/health/live/

# first super admin (asks for a password)
docker compose exec backend python manage.py create_staff --phone +998XXXXXXXXX --name "Ism Familiya" --role SUPERADMIN
```

Then in the admin panel: Settings (delivery fee, thresholds, support phone), Inventory → warehouse with its location, Products, Couriers. Couriers can sign in to the courier bot only after an admin created them.

### Server that already runs nginx

Two programs cannot both listen on port 80, so nginx keeps ports 80 and 443 and passes the three domains to Volidam on `127.0.0.1:8088`.

```bash
echo 'COMPOSE_FILE=docker-compose.yml:docker-compose.nginx.yml' >> .env
docker compose up -d
curl -I -H 'Host: volidam.co.uz' http://127.0.0.1:8088/      # must print 200

sudo cp infra/nginx/volidam.conf /etc/nginx/sites-available/volidam
sudo ln -s /etc/nginx/sites-available/volidam /etc/nginx/sites-enabled/volidam
sudo nginx -t && sudo systemctl reload nginx
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d volidam.co.uz -d api.volidam.co.uz -d admin.volidam.co.uz
```

The DNS records must exist before `certbot` runs. If port 8088 is taken, set `VOLIDAM_HTTP_PORT` in `.env` and change `proxy_pass` to match.

### Kafka over Tailscale

Containers reach the tailnet through the host: Docker forwards their traffic and masquerades it behind the host's Tailscale address. If `check_kafka` fails:

1. `tailscale status` on the host: is the broker listed and online?
2. `nc -vz <broker address> 9094` on the host. If this fails, check the tailnet's ACLs and the broker's firewall.
3. Works on the host but not in the container: the broker's `advertised.listeners` must be the Tailscale address, not `localhost` or a LAN name. Clients reconnect to the advertised address after the first contact.

## Updating

```bash
git pull
docker compose build
docker compose up -d          # migrate job runs again before the application starts
docker image prune -f
```

Migrations must be backwards compatible with the previous release (add columns nullable first, remove in a later release) because containers restart one by one.

## Services and logs

```bash
docker compose logs -f backend celery-worker payment-consumer customer-bot
docker compose exec backend python manage.py shell
docker compose restart celery-worker
```

Logs are JSON on stdout (rotated by Compose: 5 files of 20 MB per service). Caddy access logs drop `Authorization`, `Cookie` and the WebSocket `token` query parameter.

## Monitoring

* `GET /health/live/` (process), `GET /health/ready/` (DB, Redis; details with `X-Health-Token`). Point an external uptime monitor at both.
* Set `SENTRY_DSN` for error tracking (PII off, tokens scrubbed).
* Watch: outbox backlog (`events_outboxevent` rows with status PENDING/FAILED), DLQ rows, Celery queue length, disk usage of volumes.

## Scaling

* `backend` is stateless: run several replicas (`docker compose up -d --scale backend=3`; Caddy load-balances via the service name) — Channels uses Redis, so WebSocket groups work across replicas.
* `celery-worker` scales horizontally; `celery-beat` and each bot must stay at **one** instance (Telegram allows one poller per bot).
* Move PostgreSQL to a managed service with PITR, Redis to a managed instance, and media to S3-compatible storage: `cd backend && uv add "django-storages[s3]"`, rebuild, then set the `S3_*` vars (public bucket for product images, private bucket/prefix with signed URLs for proofs and attachments). Not tested in this repository yet.
