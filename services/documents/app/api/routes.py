"""Endpoint /documents, /documents/{id}/metadata e interni (/internal/*)."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import exists, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from common.errors import ProblemError
from common.pagination import Page, PageParams, page_params
from common.schemas import normalize_tags
from common.security import Principal, get_principal

from .. import metadata as meta
from ..deps import ai_client, get_session, index_queue, settings, storage
from ..models import STATUSES, Document, DocumentMetadata, DocumentTag
from ..search import SearchHit, SearchRequest, similarity_search
from ..validation import UploadRejected, check_extension, sanitize_filename, validate_content
from .schemas import (
    DocumentDetail,
    DocumentOut,
    LookupItem,
    LookupRequest,
    RejectedFile,
    TagCount,
    TagSuggestions,
    UploadResult,
)

router = APIRouter()
log = logging.getLogger("documents")


def to_out(doc: Document) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        filename=doc.filename,
        title=doc.title,
        description=doc.description,
        mime_type=doc.mime_type,
        extension=doc.extension,
        size_bytes=doc.size_bytes,
        sha256=doc.sha256,
        status=doc.status,
        error_reason=doc.error_reason,
        chunk_count=doc.chunk_count,
        tags=doc.tag_list,
        uploaded_by=doc.uploaded_by,
        created_at=doc.created_at,
        updated_by=doc.updated_by,
        updated_at=doc.updated_at,
        indexed_at=doc.indexed_at,
    )


async def get_owned(session: AsyncSession, doc_id: uuid.UUID, principal: Principal) -> Document:
    doc = await session.get(Document, doc_id)
    # 404 anche se esiste ma appartiene ad altri: non rivela l'esistenza (RNF-07)
    if doc is None or not principal.can_access(doc.uploaded_by):
        raise ProblemError(404, "Documento non trovato")
    return doc


async def preview_text(session: AsyncSession, doc_id: uuid.UUID, max_chars: int = 3000) -> str | None:
    rows = await session.execute(
        text(
            "SELECT content FROM documents.document_chunks WHERE document_id = :id "
            "ORDER BY chunk_index LIMIT 4"
        ),
        {"id": doc_id},
    )
    parts = [r[0] for r in rows]
    if not parts:
        return None
    joined = parts[0]
    for p in parts[1:]:
        joined += "\n" + p
        if len(joined) >= max_chars:
            break
    return joined[:max_chars]


def _parse_tags(raw: str | None) -> list[str]:
    if not raw:
        return []
    raw = raw.strip()
    if raw.startswith("["):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ProblemError(422, "tags: JSON non valido") from exc
        if not isinstance(data, list):
            raise ProblemError(422, "tags: atteso un array")
        return normalize_tags([str(t) for t in data])
    return normalize_tags(raw.split(","))


def _parse_metadata(raw: str | None) -> dict[str, str]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProblemError(422, "metadata: JSON non valido") from exc
    if not isinstance(data, dict):
        raise ProblemError(422, "metadata: atteso un oggetto chiave-valore")
    return meta.parse_initial_metadata(data)


# ---------------------------------------------------------------------------------------- upload


@router.post(
    "/documents",
    response_model=UploadResult,
    status_code=201,
    tags=["documenti"],
    summary="Carica uno o più file (multipart) con tag e metadati iniziali",
)
async def upload_documents(
    response: Response,
    files: list[UploadFile] = File(..., description="Uno o più file: PDF, DOCX, TXT, MD, CSV"),
    tags: str | None = Form(None, description="Tag separati da virgola oppure array JSON"),
    metadata: str | None = Form(None, description='Oggetto JSON chiave-valore, es. {"cliente": "ACME"}'),
    title: str | None = Form(None, description="Titolo (solo se si carica un singolo file)"),
    description: str | None = Form(None),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> UploadResult:
    if len(files) > settings.max_files_per_upload:
        raise ProblemError(422, f"Massimo {settings.max_files_per_upload} file per richiesta")
    tag_list = _parse_tags(tags)
    initial_meta = _parse_metadata(metadata)

    created: list[Document] = []
    rejected: list[RejectedFile] = []
    for upload in files:
        original = upload.filename or "file"
        doc_id = uuid.uuid4()
        try:
            safe_name = sanitize_filename(original)
            ext = check_extension(safe_name)
            stored = await storage.save(doc_id, safe_name, upload, settings.max_upload_bytes)
            if stored.size == 0:
                raise UploadRejected(422, "Il file è vuoto")
            check = validate_content(stored.absolute_path, ext)
        except UploadRejected as exc:
            storage.delete_dir(doc_id)
            rejected.append(RejectedFile(filename=original, status=exc.status, detail=exc.detail))
            continue

        doc_title = (title.strip() if title and len(files) == 1 else "") or safe_name.rsplit(".", 1)[0]
        doc = Document(
            id=doc_id,
            filename=safe_name,
            title=doc_title[:255],
            description=description if len(files) == 1 else None,
            mime_type=check.mime_type,
            extension=check.extension,
            size_bytes=stored.size,
            sha256=stored.sha256,
            storage_path=stored.relative_path,
            uploaded_by=principal.user_id,
            updated_by=principal.user_id,
            updated_at=datetime.now(timezone.utc),
        )
        doc.tags = [DocumentTag(tag=t) for t in tag_list]
        doc.metadata_items = [
            DocumentMetadata(key=k, value=v, updated_by=principal.user_id, updated_at=datetime.now(timezone.utc))
            for k, v in initial_meta.items()
        ]
        session.add(doc)
        created.append(doc)

    if not created:
        first = rejected[0] if rejected else None
        raise ProblemError(
            first.status if first else 422,
            "; ".join(f"{r.filename}: {r.detail}" for r in rejected) or "Nessun file ricevuto",
            rejected=[r.model_dump() for r in rejected],
        )

    await session.commit()
    for doc in created:
        await session.refresh(doc)
        await index_queue.publish(doc.id)
    if rejected:
        response.status_code = 207
    return UploadResult(documents=[to_out(d) for d in created], rejected=rejected)


# ---------------------------------------------------------------------------------------- elenco


@router.get("/documents", response_model=Page[DocumentOut], tags=["documenti"], summary="Elenca i documenti")
async def list_documents(
    tag: list[str] = Query(default=[], description="Filtra per tag (ripetibile, tutti richiesti)"),
    type: str | None = Query(default=None, description="Estensione: pdf, docx, txt, md, csv"),
    status: str | None = Query(default=None, description="uploaded, processing, indexed, error"),
    date_from: date | None = Query(default=None, description="Caricati da questa data (inclusa)"),
    date_to: date | None = Query(default=None, description="Caricati fino a questa data (inclusa)"),
    q: str | None = Query(default=None, max_length=200, description="Cerca in titolo e nome file"),
    ids: list[uuid.UUID] = Query(default=[], description="Limita a questi documenti"),
    params: PageParams = Depends(page_params),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> Page[DocumentOut]:
    stmt = select(Document)
    if not principal.is_admin:
        stmt = stmt.where(Document.uploaded_by == principal.user_id)
    for t in normalize_tags(tag):
        stmt = stmt.where(
            exists().where(DocumentTag.document_id == Document.id, DocumentTag.tag == t)
        )
    if type:
        stmt = stmt.where(Document.extension == type.lower().lstrip("."))
    if status:
        if status not in STATUSES:
            raise ProblemError(422, f"Stato non valido: usare uno tra {', '.join(STATUSES)}")
        stmt = stmt.where(Document.status == status)
    if date_from:
        stmt = stmt.where(Document.created_at >= datetime.combine(date_from, time.min, tzinfo=timezone.utc))
    if date_to:
        stmt = stmt.where(Document.created_at <= datetime.combine(date_to, time.max, tzinfo=timezone.utc))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Document.title.ilike(like), Document.filename.ilike(like)))
    if ids:
        stmt = stmt.where(Document.id.in_(ids))
    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = await session.scalars(
        stmt.order_by(Document.created_at.desc()).offset(params.offset).limit(params.limit)
    )
    return Page.build([to_out(d) for d in rows], params, total)


# ---------------------------------------------------------------------------------------- dettaglio


@router.get("/documents/{doc_id}", response_model=DocumentDetail, tags=["documenti"], summary="Dettaglio")
async def get_document(
    doc_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> DocumentDetail:
    doc = await get_owned(session, doc_id, principal)
    return DocumentDetail(
        **to_out(doc).model_dump(),
        metadata=[meta.MetadataOut.model_validate(m) for m in doc.metadata_items],
        preview=await preview_text(session, doc.id),
    )


@router.patch(
    "/documents/{doc_id}",
    response_model=DocumentOut,
    tags=["documenti"],
    summary="Modifica titolo, descrizione e tag (uploaded_by e created_at -> 422)",
)
async def update_document(
    doc_id: uuid.UUID,
    body: meta.DocumentUpdate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> DocumentOut:
    doc = await get_owned(session, doc_id, principal)
    meta.apply_update(doc, body, principal.user_id)
    await session.commit()
    await session.refresh(doc)
    return to_out(doc)


@router.delete("/documents/{doc_id}", status_code=204, tags=["documenti"], summary="Elimina file, chunk ed embedding")
async def delete_document(
    doc_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> Response:
    doc = await get_owned(session, doc_id, principal)
    await session.delete(doc)  # i chunk sono rimossi in cascata dal database
    await session.commit()
    storage.delete_dir(doc_id)
    return Response(status_code=204)


@router.get("/documents/{doc_id}/content", tags=["documenti"], summary="Download o anteprima del file originale")
async def get_content(
    doc_id: uuid.UUID,
    download: bool = Query(default=True, description="false per l'anteprima inline"),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> FileResponse:
    doc = await get_owned(session, doc_id, principal)
    path = storage.path(doc.storage_path)
    if not path.exists():
        raise ProblemError(404, "File non presente nell'archivio")
    media = doc.mime_type + ("; charset=utf-8" if doc.mime_type.startswith("text/") else "")
    return FileResponse(
        path,
        media_type=media,
        filename=doc.filename,
        content_disposition_type="attachment" if download else "inline",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post(
    "/documents/{doc_id}/reindex",
    response_model=DocumentOut,
    status_code=202,
    tags=["documenti"],
    summary="Ripete l'indicizzazione (es. dopo un errore)",
)
async def reindex(
    doc_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> DocumentOut:
    doc = await get_owned(session, doc_id, principal)
    if doc.status == "processing":
        raise ProblemError(409, "Il documento è già in elaborazione")
    doc.status = "uploaded"
    doc.error_reason = None
    await session.commit()
    await session.refresh(doc)
    await index_queue.publish(doc.id)
    return to_out(doc)


@router.post(
    "/documents/{doc_id}/suggest-tags",
    response_model=TagSuggestions,
    tags=["documenti"],
    summary="Tag suggeriti dall'AI (non applicati senza conferma)",
)
async def suggest_tags(
    doc_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> TagSuggestions:
    doc = await get_owned(session, doc_id, principal)
    if doc.status != "indexed":
        raise ProblemError(409, "Il documento non è ancora indicizzato")
    content = await preview_text(session, doc.id, max_chars=6000) or ""
    existing = [t.tag for t in await _tag_counts(session, principal, None, 80)]
    data = await ai_client.json(
        "POST",
        "/internal/suggest/tags",
        json={"text": f"{doc.title}\n{doc.description or ''}\n{content}", "existing_tags": existing},
    )
    current = set(doc.tag_list)
    return TagSuggestions(tags=[t for t in data.get("tags", []) if t not in current])


# ---------------------------------------------------------------------------------------- metadati


@router.get(
    "/documents/{doc_id}/metadata",
    response_model=list[meta.MetadataOut],
    tags=["metadati"],
    summary="Elenca i metadati personalizzati",
)
async def list_metadata(
    doc_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> list[DocumentMetadata]:
    doc = await get_owned(session, doc_id, principal)
    return list(doc.metadata_items)


@router.post(
    "/documents/{doc_id}/metadata",
    response_model=meta.MetadataOut,
    status_code=201,
    tags=["metadati"],
    summary="Aggiunge un metadato personalizzato",
)
async def add_metadata(
    doc_id: uuid.UUID,
    body: meta.MetadataIn,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> DocumentMetadata:
    doc = await get_owned(session, doc_id, principal)
    item = meta.add_metadata(doc, body.key, body.value, principal.user_id)
    await session.commit()
    return item


@router.put(
    "/documents/{doc_id}/metadata/{key}",
    response_model=meta.MetadataOut,
    tags=["metadati"],
    summary="Crea o modifica un metadato personalizzato",
)
async def put_metadata(
    doc_id: uuid.UUID,
    key: str,
    body: meta.MetadataValue,
    response: Response,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> DocumentMetadata:
    try:
        meta.validate_key(key)
    except ValueError as exc:
        raise ProblemError(422, str(exc)) from exc
    doc = await get_owned(session, doc_id, principal)
    item, created = meta.put_metadata(doc, key, body.value, principal.user_id)
    await session.commit()
    if created:
        response.status_code = 201
    return item


@router.delete(
    "/documents/{doc_id}/metadata/{key}", status_code=204, tags=["metadati"], summary="Elimina un metadato"
)
async def delete_metadata(
    doc_id: uuid.UUID,
    key: str,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> Response:
    doc = await get_owned(session, doc_id, principal)
    meta.delete_metadata(doc, key, principal.user_id)
    await session.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------------------------------- interni


async def _tag_counts(session: AsyncSession, principal: Principal, q: str | None, limit: int) -> list[TagCount]:
    stmt = (
        select(DocumentTag.tag, func.count().label("n"))
        .join(Document, Document.id == DocumentTag.document_id)
        .group_by(DocumentTag.tag)
        .order_by(func.count().desc(), DocumentTag.tag)
        .limit(limit)
    )
    if not principal.is_admin:
        stmt = stmt.where(Document.uploaded_by == principal.user_id)
    if q:
        stmt = stmt.where(DocumentTag.tag.ilike(f"{q.strip().lower()}%"))
    rows = await session.execute(stmt)
    return [TagCount(tag=r[0], count=r[1]) for r in rows]


@router.get("/internal/tags", response_model=list[TagCount], tags=["interno"])
async def internal_tags(
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> list[TagCount]:
    return await _tag_counts(session, principal, q, limit)


@router.post("/internal/search", response_model=list[SearchHit], tags=["interno"])
async def internal_search(body: SearchRequest, session: AsyncSession = Depends(get_session)) -> list[SearchHit]:
    return await similarity_search(session, body)


@router.post("/internal/documents/lookup", response_model=list[LookupItem], tags=["interno"])
async def internal_lookup(body: LookupRequest, session: AsyncSession = Depends(get_session)) -> list[LookupItem]:
    if not body.ids:
        return []
    rows = await session.scalars(select(Document).where(Document.id.in_(body.ids)))
    return [
        LookupItem(id=d.id, title=d.title, filename=d.filename, status=d.status, uploaded_by=d.uploaded_by)
        for d in rows
    ]
