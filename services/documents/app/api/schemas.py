from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from ..metadata import MetadataOut


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    title: str
    description: str | None
    mime_type: str
    extension: str
    size_bytes: int
    sha256: str
    status: str
    error_reason: str | None
    chunk_count: int
    tags: list[str]
    # Metadati di sistema: impostati dal sistema, in sola lettura (RF-21)
    uploaded_by: uuid.UUID
    created_at: datetime
    updated_by: uuid.UUID | None
    updated_at: datetime | None
    indexed_at: datetime | None


class DocumentDetail(DocumentOut):
    metadata: list[MetadataOut]
    preview: str | None = None


class RejectedFile(BaseModel):
    filename: str
    status: int
    detail: str


class UploadResult(BaseModel):
    documents: list[DocumentOut]
    rejected: list[RejectedFile]


class TagCount(BaseModel):
    tag: str
    count: int


class LookupRequest(BaseModel):
    ids: list[uuid.UUID]


class LookupItem(BaseModel):
    id: uuid.UUID
    title: str
    filename: str
    status: str
    uploaded_by: uuid.UUID


class TagSuggestions(BaseModel):
    tags: list[str]
    note: str = "Nessun tag è applicato senza conferma: usa PATCH /documents/{id} per salvarli"
