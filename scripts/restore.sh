#!/usr/bin/env bash
# Restore a database dump and (optionally) a media archive produced by backup.sh.
# Usage: scripts/restore.sh backups/db-XXXX.dump [backups/media-XXXX.tar.gz]
# DESTRUCTIVE: replaces the current database contents. Stop app services first.
set -euo pipefail
cd "$(dirname "$0")/.."
DUMP="${1:?path to db-*.dump}"
MEDIA="${2:-}"
set -a; . ./.env; set +a

read -r -p "This will overwrite database '$POSTGRES_DB'. Type the database name to continue: " CONFIRM
[ "$CONFIRM" = "$POSTGRES_DB" ] || { echo "Aborted."; exit 1; }

docker compose stop caddy customer-bot courier-bot backend celery-worker celery-beat payment-consumer consumer-notifications consumer-audit || true
docker compose up -d --wait postgres
docker compose exec -T postgres pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner < "$DUMP"

if [ -n "$MEDIA" ]; then
  docker compose run --rm --no-deps -v "$(realpath "$(dirname "$MEDIA")")":/backup --entrypoint sh backend \
    -c "tar -xzf /backup/$(basename "$MEDIA") -C /data"
fi

docker compose up -d
echo "Restore complete. Verify with: curl -fsS https://\$API_DOMAIN/health/ready/"
