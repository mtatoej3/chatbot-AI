"""schema chat: conversations, conversation_tags, conversation_documents, messages

Revision ID: 0001
Revises:
Create Date: 2026-12-01
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# asyncpg esegue un'istruzione per chiamata
STATEMENTS = [
    """
    CREATE TABLE chat.conversations (
        id         uuid PRIMARY KEY,
        owner_id   uuid NOT NULL,
        title      varchar(200) NOT NULL DEFAULT 'Nuova chat',
        category   varchar(60),
        archived   boolean NOT NULL DEFAULT false,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX ix_conversations_owner_updated ON chat.conversations (owner_id, updated_at DESC)",
    """
    CREATE TABLE chat.conversation_tags (
        conversation_id uuid NOT NULL REFERENCES chat.conversations(id) ON DELETE CASCADE,
        tag             varchar(64) NOT NULL CHECK (tag = lower(tag)),
        PRIMARY KEY (conversation_id, tag)
    )
    """,
    "CREATE INDEX ix_conversation_tags_tag ON chat.conversation_tags (tag)",
    """
    CREATE TABLE chat.conversation_documents (
        conversation_id uuid NOT NULL REFERENCES chat.conversations(id) ON DELETE CASCADE,
        document_id     uuid NOT NULL,
        added_at        timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (conversation_id, document_id)
    )
    """,
    "CREATE INDEX ix_conversation_documents_doc ON chat.conversation_documents (document_id)",
    """
    CREATE TABLE chat.messages (
        id              uuid PRIMARY KEY,
        conversation_id uuid NOT NULL REFERENCES chat.conversations(id) ON DELETE CASCADE,
        role            varchar(16) NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
        content         text NOT NULL,
        model           varchar(120),
        sources         jsonb NOT NULL DEFAULT '[]'::jsonb,
        created_at      timestamptz NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX ix_messages_conversation_created ON chat.messages (conversation_id, created_at)",
    # Immutabilità di created_at anche a livello di database (§7)
    """
    CREATE OR REPLACE FUNCTION chat.protect_created_at() RETURNS trigger AS $$
    BEGIN
      IF NEW.created_at IS DISTINCT FROM OLD.created_at
         OR NEW.owner_id IS DISTINCT FROM OLD.owner_id THEN
        RAISE EXCEPTION 'created_at e owner_id della conversazione non sono modificabili';
      END IF;
      RETURN NEW;
    END;
    $$ LANGUAGE plpgsql
    """,
    """
    CREATE TRIGGER trg_protect_created_at
    BEFORE UPDATE ON chat.conversations
    FOR EACH ROW EXECUTE FUNCTION chat.protect_created_at()
    """,
]


def upgrade() -> None:
    for stmt in STATEMENTS:
        op.execute(stmt)


def downgrade() -> None:
    for stmt in (
        "DROP TRIGGER IF EXISTS trg_protect_created_at ON chat.conversations",
        "DROP FUNCTION IF EXISTS chat.protect_created_at()",
        "DROP TABLE IF EXISTS chat.messages",
        "DROP TABLE IF EXISTS chat.conversation_documents",
        "DROP TABLE IF EXISTS chat.conversation_tags",
        "DROP TABLE IF EXISTS chat.conversations",
    ):
        op.execute(stmt)
