#!/usr/bin/env bash
# Ripristino di un backup creato da backup.sh (prova di ripristino documentata, RNF-12).
#
# Uso (dalla radice del repository, con lo stack avviato):
#   deploy/backup/restore.sh ./backups/20261201T023000Z
#
# ATTENZIONE: sovrascrive database e file attuali.
set -euo pipefail

SRC="${1:?indicare la cartella del backup}"
PROJECT="${COMPOSE_PROJECT_NAME:-piattaforma-ai}"
COMPOSE="${COMPOSE:-docker compose}"

( cd "$SRC" && sha256sum -c SHA256SUMS )

read -r -p "Ripristinare $SRC sovrascrivendo i dati attuali? [si/NO] " answer
[ "$answer" = "si" ] || { echo "annullato"; exit 1; }

echo "Arresto dei servizi applicativi..."
$COMPOSE stop gateway auth-service chat-service document-service ingestion-worker

echo "Ripristino del database..."
$COMPOSE exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --role="$POSTGRES_USER"' < "$SRC/database.dump" || true
# I proprietari degli schemi tornano ai ruoli dei servizi
$COMPOSE exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' <<'SQL'
ALTER SCHEMA auth OWNER TO auth_svc;
ALTER SCHEMA chat OWNER TO chat_svc;
ALTER SCHEMA documents OWNER TO docs_svc;
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT schemaname, tablename FROM pg_tables WHERE schemaname IN ('auth','chat','documents') LOOP
    EXECUTE format('ALTER TABLE %I.%I OWNER TO %I', r.schemaname, r.tablename,
      CASE r.schemaname WHEN 'auth' THEN 'auth_svc' WHEN 'chat' THEN 'chat_svc' ELSE 'docs_svc' END);
  END LOOP;
END $$;
SQL

echo "Ripristino dei file..."
docker run --rm \
  -v "${PROJECT}_files:/data/files" \
  -v "$(cd "$SRC" && pwd):/backup:ro" \
  alpine:3.20 sh -c 'rm -rf /data/files/* && tar -xzf /backup/files.tar.gz -C /data && chown -R 10001:10001 /data/files'

echo "Riavvio dei servizi..."
$COMPOSE start auth-service chat-service document-service ingestion-worker gateway
echo "Ripristino completato."
