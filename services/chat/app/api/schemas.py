from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from common.schemas import ImmutableFieldsGuard


class ConversationCreate(ImmutableFieldsGuard):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"title": "Analisi contratto", "tags": ["contratti"], "document_ids": []}]},
    )

    title: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=60)
    tags: list[str] = Field(default_factory=list, max_length=50)
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)


class ConversationUpdate(ImmutableFieldsGuard):
    """Campi modificabili. created_at/created_by non sono accettati (422)."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"title": "Nuovo titolo", "category": "legale", "archived": False}]},
    )

    title: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=60)
    tags: list[str] | None = Field(default=None, max_length=50)
    archived: bool | None = None


class AttachedDocument(BaseModel):
    id: uuid.UUID
    title: str
    filename: str | None = None
    status: str | None = None
    removed: bool = False


class ConversationOut(BaseModel):
    id: uuid.UUID
    owner_id: uuid.UUID
    title: str
    category: str | None
    archived: bool
    tags: list[str]
    document_ids: list[uuid.UUID]
    created_at: datetime
    updated_at: datetime


class ConversationDetail(ConversationOut):
    documents: list[AttachedDocument]
    message_count: int


class MessageCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"examples": [{"content": "Quali sono le penali previste dal contratto?"}]}
    )

    content: str = Field(min_length=1, max_length=20000)


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    model: str | None
    sources: list[dict[str, Any]]
    created_at: datetime


class ExchangeOut(BaseModel):
    user_message: MessageOut
    assistant_message: MessageOut
    suggest_title: bool = False


class DocumentsAttach(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_ids: list[uuid.UUID] = Field(max_length=50)


class TagCount(BaseModel):
    tag: str
    count: int
