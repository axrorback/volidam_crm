#!/usr/bin/env bash
# Back up PostgreSQL (custom format) and media volumes.
# Usage: scripts/backup.sh [backup-dir]   (default ./backups)
# Schedule daily via cron and copy the result off the server (e.g. rclone to S3).
set -euo pipefail
cd "$(dirname "$0")/.."
DEST="${1:-./backups}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$DEST"
set -a; . ./.env; set +a

echo "Dumping database..."
docker compose exec -T postgres pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc --no-owner > "$DEST/db-$STAMP.dump"

echo "Archiving media (public and private)..."
docker compose run --rm --no-deps -v "$(realpath "$DEST")":/backup --entrypoint sh backend \
  -c "tar -czf /backup/media-$STAMP.tar.gz -C /data media private"

# Keep the last 14 local backups of each kind.
ls -1t "$DEST"/db-*.dump 2>/dev/null | tail -n +15 | xargs -r rm --
ls -1t "$DEST"/media-*.tar.gz 2>/dev/null | tail -n +15 | xargs -r rm --
echo "Done: $DEST/db-$STAMP.dump, $DEST/media-$STAMP.tar.gz"
