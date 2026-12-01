#!/usr/bin/env bash
# Backup giornaliero del database e del volume dei file (RNF-12).
#
# Uso (dalla radice del repository):
#   deploy/backup/backup.sh [cartella_destinazione]
# Cron (ogni notte alle 02:30, conserva 14 giorni):
#   30 2 * * * cd /opt/piattaforma-ai && deploy/backup/backup.sh /var/backups/piattaforma-ai >> /var/log/piattaforma-backup.log 2>&1
#
# Ripristino documentato in deploy/backup/restore.sh
set -euo pipefail

DEST="${1:-./backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
PROJECT="${COMPOSE_PROJECT_NAME:-piattaforma-ai}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
TARGET="$DEST/$STAMP"
COMPOSE="${COMPOSE:-docker compose}"

mkdir -p "$TARGET"
echo "[$(date -u +%FT%TZ)] backup in $TARGET"

# 1. Database: dump in formato custom (ripristinabile con pg_restore)
$COMPOSE exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$TARGET/database.dump"

# 2. Volume dei file caricati (letto in sola lettura da un container temporaneo)
docker run --rm \
  -v "${PROJECT}_files:/data/files:ro" \
  -v "$(cd "$TARGET" && pwd):/backup" \
  alpine:3.20 tar -czf /backup/files.tar.gz -C /data files

# 3. Checksum per verificare l'integrità
( cd "$TARGET" && sha256sum database.dump files.tar.gz > SHA256SUMS )

# 4. Rotazione
find "$DEST" -mindepth 1 -maxdepth 1 -type d -mtime "+$RETENTION_DAYS" -exec rm -rf {} +

echo "[$(date -u +%FT%TZ)] backup completato: $(du -sh "$TARGET" | cut -f1)"
