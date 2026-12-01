"""schema documents: documents, document_tags, document_metadata, document_chunks (vector, HNSW)

Revision ID: 0001
Revises:
Create Date: 2026-12-01

La dimensione dei vettori dipende dal modello di embedding (EMBED_DIM, 768 per
nomic-embed-text). Cambiare modello richiede una nuova migrazione e la
reindicizzazione di tutti i chunk.
"""

import os
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

EMBED_DIM = int(os.environ.get("EMBED_DIM", "768"))


def split_sql(script: str) -> list[str]:
    """Divide uno script SQL in istruzioni, rispettando i blocchi $$ ... $$.

    asyncpg esegue un'istruzione per chiamata (prepared statement)."""
    lines = [ln for ln in script.splitlines() if not ln.strip().startswith("--")]
    statements, buf, in_dollar = [], [], False
    text = "\n".join(lines)
    i = 0
    while i < len(text):
        if text.startswith("$$", i):
            in_dollar = not in_dollar
            buf.append("$$")
            i += 2
            continue
        ch = text[i]
        if ch == ";" and not in_dollar:
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


SCHEMA_SQL = f"""
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;

CREATE TABLE documents.documents (
    id           uuid PRIMARY KEY,
    filename     varchar(255) NOT NULL,
    title        varchar(255) NOT NULL,
    description  text,
    mime_type    varchar(127) NOT NULL,
    extension    varchar(10) NOT NULL,
    size_bytes   bigint NOT NULL,
    sha256       varchar(64) NOT NULL,
    storage_path varchar(512) NOT NULL,
    status       varchar(20) NOT NULL DEFAULT 'uploaded'
                 CHECK (status IN ('uploaded', 'processing', 'indexed', 'error')),
    error_reason text,
    chunk_count  integer NOT NULL DEFAULT 0,
    uploaded_by  uuid NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_by   uuid,
    updated_at   timestamptz,
    indexed_at   timestamptz
);
CREATE INDEX ix_documents_owner_created ON documents.documents (uploaded_by, created_at DESC);
CREATE INDEX ix_documents_status ON documents.documents (status);

CREATE TABLE documents.document_tags (
    document_id uuid NOT NULL REFERENCES documents.documents(id) ON DELETE CASCADE,
    tag         varchar(64) NOT NULL CHECK (tag = lower(tag)),
    PRIMARY KEY (document_id, tag)
);
CREATE INDEX ix_document_tags_tag ON documents.document_tags (tag);

CREATE TABLE documents.document_metadata (
    document_id uuid NOT NULL REFERENCES documents.documents(id) ON DELETE CASCADE,
    key         varchar(64) NOT NULL,
    value       text NOT NULL,
    updated_by  uuid NOT NULL,
    updated_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (document_id, key)
);

CREATE TABLE documents.document_chunks (
    id          uuid PRIMARY KEY,
    document_id uuid NOT NULL REFERENCES documents.documents(id) ON DELETE CASCADE,
    chunk_index integer NOT NULL,
    content     text NOT NULL,
    embedding   public.vector({EMBED_DIM}) NOT NULL,
    page        integer,
    token_count integer,
    UNIQUE (document_id, chunk_index)
);
CREATE INDEX ix_document_chunks_embedding
    ON documents.document_chunks USING hnsw (embedding public.vector_cosine_ops);
"""


def upgrade() -> None:
    for stmt in split_sql(SCHEMA_SQL):
        op.execute(stmt)
    triggers = Path(__file__).resolve().parents[2] / "triggers.sql"
    for stmt in split_sql(triggers.read_text(encoding="utf-8")):
        op.execute(stmt)


def downgrade() -> None:
    for stmt in (
        "DROP TRIGGER IF EXISTS trg_protect_system_fields ON documents.documents",
        "DROP FUNCTION IF EXISTS documents.protect_system_fields()",
        "DROP TABLE IF EXISTS documents.document_chunks",
        "DROP TABLE IF EXISTS documents.document_metadata",
        "DROP TABLE IF EXISTS documents.document_tags",
        "DROP TABLE IF EXISTS documents.documents",
    ):
        op.execute(stmt)
