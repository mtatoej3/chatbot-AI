#!/bin/bash
# Eseguito da PostgreSQL solo alla prima inizializzazione del volume pgdata.
# Crea l'estensione pgvector, un utente DB per servizio e uno schema per servizio:
# ogni servizio legge e scrive solo il proprio schema (§7).
set -euo pipefail

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v auth_pw="$AUTH_DB_PASSWORD" -v chat_pw="$CHAT_DB_PASSWORD" -v docs_pw="$DOCS_DB_PASSWORD" <<'EOSQL'
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;

CREATE ROLE auth_svc LOGIN PASSWORD :'auth_pw';
CREATE ROLE chat_svc LOGIN PASSWORD :'chat_pw';
CREATE ROLE docs_svc LOGIN PASSWORD :'docs_pw';

CREATE SCHEMA IF NOT EXISTS auth AUTHORIZATION auth_svc;
CREATE SCHEMA IF NOT EXISTS chat AUTHORIZATION chat_svc;
CREATE SCHEMA IF NOT EXISTS documents AUTHORIZATION docs_svc;

-- Nessun servizio può creare oggetti nello schema public o leggere gli schemi altrui
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO auth_svc, chat_svc, docs_svc;
REVOKE ALL ON SCHEMA auth FROM PUBLIC;
REVOKE ALL ON SCHEMA chat FROM PUBLIC;
REVOKE ALL ON SCHEMA documents FROM PUBLIC;

ALTER ROLE auth_svc SET search_path = auth, public;
ALTER ROLE chat_svc SET search_path = chat, public;
ALTER ROLE docs_svc SET search_path = documents, public;
EOSQL

echo "init-db: schemi auth, chat, documents e ruoli per servizio creati"
