"""Titolo, categoria e tag suggeriti dopo il primo scambio (RF-12)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from common.http_client import InternalClient

from .models import Conversation, ConversationTag, Message


class ConversationSuggestion(BaseModel):
    title: str
    category: str
    tags: list[str] = []
    note: str = "Suggerimento non applicato: conferma con PATCH /conversations/{id}"


async def user_tags(session: AsyncSession, owner_id: uuid.UUID, limit: int = 50) -> list[str]:
    rows = await session.execute(
        select(ConversationTag.tag, func.count())
        .join(Conversation, Conversation.id == ConversationTag.conversation_id)
        .where(Conversation.owner_id == owner_id)
        .group_by(ConversationTag.tag)
        .order_by(func.count().desc())
        .limit(limit)
    )
    return [r[0] for r in rows]


async def user_categories(session: AsyncSession, owner_id: uuid.UUID, limit: int = 30) -> list[str]:
    rows = await session.execute(
        select(Conversation.category, func.count())
        .where(Conversation.owner_id == owner_id, Conversation.category.is_not(None))
        .group_by(Conversation.category)
        .order_by(func.count().desc())
        .limit(limit)
    )
    return [r[0] for r in rows if r[0]]


async def suggest_for(
    session: AsyncSession, ai: InternalClient, conversation: Conversation
) -> ConversationSuggestion:
    msgs = list(
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at, Message.id)
            .limit(4)
        )
    )
    data = await ai.json(
        "POST",
        "/internal/suggest/conversation",
        json={
            "messages": [{"role": m.role, "content": m.content} for m in msgs if m.role != "system"],
            "user_tags": await user_tags(session, conversation.owner_id),
            "categories": await user_categories(session, conversation.owner_id),
        },
    )
    return ConversationSuggestion(
        title=data["title"], category=data["category"], tags=data.get("tags", [])
    )
