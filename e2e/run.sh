#!/usr/bin/env bash
# Builds the real containers and walks two orders through them. Needs no secrets.
# Usage: e2e/run.sh        (works in a throwaway Compose project; your .env is not touched)
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -e .env ] && ! cmp -s .env e2e/ci.env; then
  echo "A real .env exists here. Run this test in a separate checkout." >&2
  exit 1
fi
cp e2e/ci.env .env

compose() { docker compose -p volidam-e2e -f docker-compose.yml -f docker-compose.nginx.yml -f e2e/docker-compose.ci.yml "$@"; }
finish() {
  status=$?
  [ "$status" -eq 0 ] || compose logs --tail 80 backend celery-worker payment-consumer
  compose down -v --remove-orphans >/dev/null 2>&1
  rm -f .env
  exit "$status"
}
trap finish EXIT
smoke() { compose exec -T backend python - "$@" < e2e/smoke.py; }

compose build
compose up -d --wait kafka
compose exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --topic payment.click >/dev/null
compose up -d --wait backend celery-worker celery-beat payment-consumer frontend admin
compose run --rm --no-deps payment-consumer python manage.py check_kafka
compose exec -T backend python manage.py seed_demo

# Public routing as the server's nginx uses it: HTTPS ends in front of Caddy.
compose up -d caddy
via_nginx() {
  curl -fsS --retry 10 --retry-all-errors --retry-delay 1 -o /dev/null -w '%{http_code}\n' \
    -H "Host: $1" -H 'X-Forwarded-Proto: https' -H 'X-Forwarded-For: 203.0.113.7' "http://127.0.0.1:8088$2" | grep -qx 200
}
domain() { sed -n "s/^$1=//p" .env; }
via_nginx "$(domain API_DOMAIN)" /api/v1/config/
via_nginx "$(domain MINI_APP_DOMAIN)" /
via_nginx "$(domain MINI_APP_DOMAIN)" /courier/orders/x
via_nginx "$(domain MINI_APP_DOMAIN)" /api/v1/config/
via_nginx "$(domain ADMIN_DOMAIN)" /

smoke cash
# The payment arrives while our consumer is down and must not be lost.
compose stop payment-consumer
smoke click --consumer-stopped
compose start payment-consumer
smoke paid
echo "Integration test passed."
