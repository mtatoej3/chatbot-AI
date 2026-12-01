"""schema auth: users, api_keys

Revision ID: 0001
Revises:
Create Date: 2026-12-01
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# asyncpg esegue un'istruzione per chiamata: niente script multi-istruzione
STATEMENTS = [
    """
    CREATE TABLE auth.users (
        id            uuid PRIMARY KEY,
        email         varchar(320) NOT NULL UNIQUE,
        password_hash text NOT NULL,
        role          varchar(20) NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
        is_active     boolean NOT NULL DEFAULT true,
        created_at    timestamptz NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE auth.api_keys (
        id           uuid PRIMARY KEY,
        name         varchar(120) NOT NULL,
        key_hash     varchar(64) NOT NULL UNIQUE,
        key_prefix   varchar(16) NOT NULL,
        scopes       text[] NOT NULL,
        created_by   uuid NOT NULL REFERENCES auth.users(id),
        created_at   timestamptz NOT NULL DEFAULT now(),
        revoked_at   timestamptz,
        last_used_at timestamptz
    )
    """,
]


def upgrade() -> None:
    for stmt in STATEMENTS:
        op.execute(stmt)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS auth.api_keys")
    op.execute("DROP TABLE IF EXISTS auth.users")
