# Backup and restore

What must be backed up:

| Data | Location | Method |
|---|---|---|
| PostgreSQL (all business data) | volume `pgdata` | `pg_dump -Fc` |
| Public media (product images, banners) | volume `media` → `/data/media` | tar |
| Private media (delivery proofs, support attachments) | volume `private_media` → `/data/private` | tar (contains personal data: encrypt at rest) |
| Configuration | `.env`, `secrets/` | password manager / secret store, **not** with the data backups |

Redis (cache, channel layer, Celery queue) and Kafka (events are already persisted in the outbox table) do not need backups for recovery.

## Scripts

```bash
scripts/backup.sh [/var/backups/volidam]     # db-<UTC>.dump + media-<UTC>.tar.gz, keeps the last 14 of each
scripts/restore.sh backups/db-<UTC>.dump [backups/media-<UTC>.tar.gz]   # asks you to type the DB name
```

`restore.sh` stops the application containers, runs `pg_restore --clean --if-exists`, extracts media, and starts everything again.

## Schedule (cron)

```cron
30 2 * * * cd /opt/volidam && scripts/backup.sh /var/backups/volidam >> /var/log/volidam-backup.log 2>&1
```

Copy backups off the server every day (e.g. `rclone copy /var/backups/volidam remote:volidam-backups` to an S3 bucket with versioning and lifecycle rules), encrypted (rclone crypt or `age`).

## Restore drill

Test monthly on a separate machine:

1. Fresh clone, same `.env` (different domains), `docker compose up -d db`.
2. `scripts/restore.sh <dump> <media>`.
3. Check `/health/ready/`, log into admin, open a recent order and a delivery proof photo.

Recovery objectives with this setup: RPO ≈ 24 h (daily dump). For a lower RPO use a managed PostgreSQL with point-in-time recovery or WAL archiving (e.g. `wal-g`).
