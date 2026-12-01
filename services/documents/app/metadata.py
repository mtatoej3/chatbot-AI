"""CRUD dei metadati e campi descrittivi; campi immutabili -> 422 (RF-20..RF-23)."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from common.errors import ProblemError
from common.schemas import SYSTEM_FIELDS, ImmutableFieldsGuard, normalize_tags

from .models import Document, DocumentMetadata, DocumentTag

KEY_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}$")
MAX_VALUE_LENGTH = 4000
MAX_METADATA_PER_DOCUMENT = 100

# Nomi riservati: non possono essere usati come chiavi dei metadati personalizzati
RESERVED_KEYS = SYSTEM_FIELDS | {"filename", "mime_type", "size_bytes", "sha256", "status", "storage_path"}


def validate_key(key: str) -> str:
    if not KEY_PATTERN.match(key):
        raise ValueError(
            "Chiave non valida: 1-64 caratteri tra lettere, numeri, '_', '.', '-' (iniziale alfanumerica)"
        )
    if key.lower() in RESERVED_KEYS:
        raise ValueError(f"La chiave '{key}' è riservata a un campo di sistema e non è modificabile")
    return key


class DocumentUpdate(ImmutableFieldsGuard):
    """Campi descrittivi modificabili. uploaded_by, created_by e created_at non esistono qui:
    un body che li contiene riceve 422 con messaggio esplicito (RF-22)."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"title": "Contratto 2026", "description": "Versione firmata", "tags": ["contratti"]}]
        },
    )

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    tags: list[str] | None = Field(default=None, max_length=50)


class MetadataIn(ImmutableFieldsGuard):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"key": "cliente", "value": "ACME"}]})

    key: str
    value: str = Field(max_length=MAX_VALUE_LENGTH)

    @field_validator("key")
    @classmethod
    def _key(cls, v: str) -> str:
        return validate_key(v)


class MetadataValue(ImmutableFieldsGuard):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"value": "ACME S.p.A."}]})

    value: str = Field(max_length=MAX_VALUE_LENGTH)


class MetadataOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    value: str
    updated_by: uuid.UUID
    updated_at: datetime


def _now() -> datetime:
    return datetime.now(timezone.utc)


def touch(doc: Document, user_id: uuid.UUID) -> None:
    doc.updated_by = user_id
    doc.updated_at = _now()


def set_tags(doc: Document, tags: list[str]) -> None:
    wanted = normalize_tags(tags)
    current = {t.tag: t for t in doc.tags}
    for tag, obj in current.items():
        if tag not in wanted:
            doc.tags.remove(obj)
    for tag in wanted:
        if tag not in current:
            doc.tags.append(DocumentTag(tag=tag))


def apply_update(doc: Document, body: DocumentUpdate, user_id: uuid.UUID) -> None:
    data = body.model_dump(exclude_unset=True)
    if "title" in data and data["title"] is not None:
        doc.title = data["title"].strip()
    if "description" in data:
        doc.description = data["description"]
    if "tags" in data and data["tags"] is not None:
        set_tags(doc, data["tags"])
    touch(doc, user_id)


def find_metadata(doc: Document, key: str) -> DocumentMetadata | None:
    return next((m for m in doc.metadata_items if m.key == key), None)


def add_metadata(doc: Document, key: str, value: str, user_id: uuid.UUID) -> DocumentMetadata:
    if find_metadata(doc, key) is not None:
        raise ProblemError(409, f"Il metadato '{key}' esiste già: usa PUT per modificarlo")
    if len(doc.metadata_items) >= MAX_METADATA_PER_DOCUMENT:
        raise ProblemError(422, f"Massimo {MAX_METADATA_PER_DOCUMENT} metadati per documento")
    item = DocumentMetadata(key=key, value=value, updated_by=user_id, updated_at=_now())
    doc.metadata_items.append(item)
    touch(doc, user_id)
    return item


def put_metadata(doc: Document, key: str, value: str, user_id: uuid.UUID) -> tuple[DocumentMetadata, bool]:
    validate_key(key)
    item = find_metadata(doc, key)
    created = item is None
    if item is None:
        item = DocumentMetadata(key=key, value=value, updated_by=user_id, updated_at=_now())
        doc.metadata_items.append(item)
    else:
        item.value = value
        item.updated_by = user_id
        item.updated_at = _now()
    touch(doc, user_id)
    return item, created


def delete_metadata(doc: Document, key: str, user_id: uuid.UUID) -> None:
    item = find_metadata(doc, key)
    if item is None:
        raise ProblemError(404, f"Metadato '{key}' non trovato")
    doc.metadata_items.remove(item)
    touch(doc, user_id)


def parse_initial_metadata(raw: dict[str, object]) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in raw.items():
        try:
            validate_key(str(k))
        except ValueError as exc:
            raise ProblemError(422, str(exc)) from exc
        value = "" if v is None else str(v)
        if len(value) > MAX_VALUE_LENGTH:
            raise ProblemError(422, f"Il valore del metadato '{k}' supera {MAX_VALUE_LENGTH} caratteri")
        out[str(k)] = value
    return out


async def save(session: AsyncSession) -> None:
    await session.commit()
