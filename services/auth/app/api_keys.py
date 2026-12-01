"""API key: creazione (chiave mostrata una sola volta), hash, revoca, scope (RF-03)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from common.security import VALID_SCOPES, generate_api_key, hash_api_key

from .models import ApiKey


def normalize_scopes(scopes: list[str]) -> list[str]:
    cleaned = sorted({s.strip().lower() for s in scopes if s.strip()})
    invalid = [s for s in cleaned if s not in VALID_SCOPES]
    if invalid:
        raise ValueError(f"Scope non validi: {', '.join(invalid)} (ammessi: read, write)")
    if not cleaned:
        raise ValueError("Indicare almeno uno scope")
    return cleaned


async def create_key(
    session: AsyncSession, name: str, scopes: list[str], created_by: uuid.UUID
) -> tuple[ApiKey, str]:
    plain = generate_api_key()
    key = ApiKey(
        name=name.strip(),
        key_hash=hash_api_key(plain),
        key_prefix=plain[:10],
        scopes=normalize_scopes(scopes),
        created_by=created_by,
    )
    session.add(key)
    await session.commit()
    await session.refresh(key)
    return key, plain


async def verify_key(session: AsyncSession, plain: str) -> ApiKey | None:
    key = await session.scalar(
        select(ApiKey).where(ApiKey.key_hash == hash_api_key(plain), ApiKey.revoked_at.is_(None))
    )
    if key is not None:
        await session.execute(
            update(ApiKey).where(ApiKey.id == key.id).values(last_used_at=datetime.now(timezone.utc))
        )
        await session.commit()
    return key


async def revoke_key(session: AsyncSession, key_id: uuid.UUID) -> ApiKey | None:
    key = await session.get(ApiKey, key_id)
    if key is None:
        return None
    if key.revoked_at is None:
        key.revoked_at = datetime.now(timezone.utc)
        await session.commit()
    return key
