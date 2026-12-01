# Piattaforma AI Native (Chat, Documenti, Metadati)

Piattaforma self-hosted con chat AI servita da **Ollama**, documenti usati come contesto (**RAG** con
pgvector), tag e metadati, esposta anche via **API REST** (`/api/v1`). Implementa l'SRS in
`../documentazione/`.

```
frontend (React + PrimeReact, nginx) ──► gateway (FastAPI: JWT/API key, rate limit, routing, OpenAPI)
                                            ├─► auth-service      utenti, login, JWT, API key   (schema auth)
                                            ├─► chat-service      chat, messaggi, RAG, SSE      (schema chat)
                                            ├─► document-service  upload, tag, metadati, ricerca (schema documents + volume file)
                                            └─► ai-service        unico client di Ollama
document-service ──RabbitMQ──► ingestion-worker  estrazione testo, chunking, embedding
PostgreSQL 16 + pgvector · RabbitMQ · Ollama        (nessuna porta pubblicata: rete interna)
```

## Avvio rapido (sviluppo)

Requisiti: Docker Desktop (o Docker Engine + Compose v2), ~10 GB liberi per immagini e modelli.

```bash
cp .env.example .env          # poi sostituire i valori "change-me" (JWT_SECRET >= 32 caratteri)
docker compose up -d --build  # RNF-16: un solo comando
```

- UI: <http://localhost> — accesso con `ADMIN_EMAIL` / `ADMIN_PASSWORD` del file `.env`
- API e documentazione OpenAPI: <http://localhost:8000/api/v1/docs>
- Console RabbitMQ (solo sviluppo): <http://127.0.0.1:15672>

Al primo avvio `ai-service` scarica i modelli indicati in `.env` (`OLLAMA_CHAT_MODEL`,
`OLLAMA_EMBED_MODEL`): può richiedere diversi minuti. Lo stato è visibile in
*Amministrazione → Modelli* o su `docker compose logs -f ai-service`. Finché i modelli non sono
pronti, chat e indicizzazione rispondono con errore 503 (i documenti caricati nel frattempo
finiscono in stato *errore* e si possono reindicizzare dal dettaglio).

Senza GPU usare un modello piccolo (default `llama3.2:3b`). Per provare la piattaforma senza
Ollama impostare `LLM_FAKE=true` (risposte e embedding finti ma deterministici).

`docker-compose.override.yml` viene caricato automaticamente e abilita l'hot reload del codice
Python. Il frontend si può sviluppare con `cd frontend && npm install && npm run dev`
(<http://localhost:5173>, proxy verso il gateway su `:8000`).

## Staging e produzione

```bash
cp deploy/.env.production.example deploy/.env.production   # compilare segreti e DOMAIN
docker compose --env-file deploy/.env.production \
  -f docker-compose.yml -f docker-compose.gpu.yml -f deploy/reverse-proxy/docker-compose.proxy.yml up -d --build
```

- `docker-compose.gpu.yml` assegna la GPU NVIDIA a Ollama (richiede NVIDIA Container Toolkit).
- `deploy/reverse-proxy/` aggiunge Caddy con HTTPS automatico davanti alla piattaforma.
- Backup giornaliero (RNF-12): `deploy/backup/backup.sh` (cron di esempio nello script),
  ripristino con `deploy/backup/restore.sh`.

## API per sistemi esterni

Un amministratore crea una API key in *Amministrazione → API key* (scope `read` e/o `write`;
la chiave è mostrata una sola volta e salvata solo come hash).

```bash
KEY=pak_...
# carica un documento con tag e metadati
curl -H "X-API-Key: $KEY" -F files=@contratto.pdf -F 'tags=["contratti"]' \
     -F 'metadata={"cliente":"ACME"}' http://localhost:8000/api/v1/documents
# crea una chat con il documento allegato e fai una domanda (JSON completo)
curl -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
     -d '{"title":"Analisi","document_ids":["<id>"]}' http://localhost:8000/api/v1/conversations
curl -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
     -d '{"content":"Quali penali prevede?"}' http://localhost:8000/api/v1/conversations/<id>/messages
# stessa richiesta in streaming SSE
curl -N -H "X-API-Key: $KEY" -H 'Accept: text/event-stream' -H 'Content-Type: application/json' \
     -d '{"content":"Riassumi"}' http://localhost:8000/api/v1/conversations/<id>/messages
```

Le risorse create con una API key appartengono alla chiave stessa. Errori in formato Problem
Details (RFC 9457); paginazione `page`/`size` (max 100); header `X-Request-ID` propagato.
Webhook di fine indicizzazione (RF-26): impostare `INDEXING_WEBHOOK_URL` (firma HMAC opzionale
in `X-Signature-SHA256` con `WEBHOOK_SECRET`).

## Test

| Livello | Comando |
|---|---|
| Unitari/API per servizio | `cd services/<servizio> && pip install -e ../../libs/common[db] -e .[dev] && pytest` |
| Lint e tipi Python | `ruff check app` · `mypy app` |
| Frontend | `cd frontend && npm test && npm run lint` |
| End-to-end (stack avviato) | `cd e2e && npm install && npx playwright install chromium && E2E_PASSWORD=... npm test` |

I test portano l'ID del requisito nel nome (es. `test_RF22_...`). I test dei servizi usano un
client LLM finto (`LLMClient`/`FakeLLMClient`) e non richiedono Ollama.

## Scelte sui punti aperti (§10 dell'SRS)

Implementate le proposte dell'SRS: campi immutabili `uploaded_by`/`created_at` (documento) e
`created_at` (chat), protetti anche da trigger; formati PDF, DOCX, TXT, MD, CSV fino a 20 MB
(nessun OCR: i PDF scansionati vanno in stato *errore* con il motivo); RabbitMQ; volume Docker
per i file; categorie testo libero proposte dall'AI; risorse private per utente; JWT interno;
streaming SSE. Modelli configurabili da `.env`.

Limiti noti: il rate limit è in memoria (una replica del gateway; con più repliche serve Redis);
la cache delle API key nel gateway fa sì che una revoca abbia effetto entro 30 secondi.
