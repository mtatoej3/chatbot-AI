"""Endpoint /conversations, /conversations/{id}/messages, /conversations/{id}/documents."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from datetime import date, datetime, time, timezone
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from common.errors import ProblemError
from common.pagination import Page, PageParams, page_params
from common.schemas import normalize_tag, normalize_tags
from common.security import Principal, get_principal

from .. import rag
from ..deps import ai_client, db, documents_client, get_session, settings
from ..models import Conversation, ConversationDocument, ConversationTag, Message
from ..prompt import HistoryMessage
from ..streaming import GenerationError, sse_event, stream_tokens, wants_sse
from ..suggest import ConversationSuggestion, suggest_for, user_categories
from .schemas import (
    AttachedDocument,
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    ConversationUpdate,
    DocumentsAttach,
    ExchangeOut,
    MessageCreate,
    MessageOut,
    TagCount,
)

router = APIRouter()
log = logging.getLogger("chat")

DEFAULT_TITLE = "Nuova chat"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def to_out(c: Conversation) -> ConversationOut:
    return ConversationOut(
        id=c.id,
        owner_id=c.owner_id,
        title=c.title,
        category=c.category,
        archived=c.archived,
        tags=c.tag_list,
        document_ids=c.document_ids,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


async def get_owned(session: AsyncSession, conv_id: uuid.UUID, principal: Principal) -> Conversation:
    conv = await session.get(Conversation, conv_id)
    if conv is None or not principal.can_access(conv.owner_id):
        raise ProblemError(404, "Conversazione non trovata")
    return conv


def _set_tags(conv: Conversation, tags: list[str]) -> None:
    wanted = normalize_tags(tags)
    current = {t.tag: t for t in conv.tags}
    for tag, obj in current.items():
        if tag not in wanted:
            conv.tags.remove(obj)
    for tag in wanted:
        if tag not in current:
            conv.tags.append(ConversationTag(tag=tag))


async def _validate_documents(ids: list[uuid.UUID], owner_id: uuid.UUID, principal: Principal) -> list[uuid.UUID]:
    unique = list(dict.fromkeys(ids))
    if not unique:
        return []
    found = await rag.lookup_documents(documents_client, unique)
    invalid = [
        str(i)
        for i in unique
        if str(i) not in found
        or (str(found[str(i)]["uploaded_by"]) != str(owner_id) and not principal.is_admin)
    ]
    if invalid:
        raise ProblemError(422, f"Documenti inesistenti o non accessibili: {', '.join(invalid)}")
    return unique


def _set_documents(conv: Conversation, ids: list[uuid.UUID]) -> None:
    current = {d.document_id: d for d in conv.documents}
    for doc_id, obj in current.items():
        if doc_id not in ids:
            conv.documents.remove(obj)
    for doc_id in ids:
        if doc_id not in current:
            conv.documents.append(ConversationDocument(document_id=doc_id, added_at=_now()))


# ---------------------------------------------------------------------------------------- conversazioni


@router.get(
    "/conversations",
    response_model=Page[ConversationOut],
    tags=["chat"],
    summary="Elenca e cerca le chat (filtri: tag, categoria, q, da, a)",
)
async def list_conversations(
    tag: list[str] = Query(default=[], description="Filtra per tag (ripetibile, tutti richiesti)"),
    category: str | None = Query(default=None, alias="categoria", description="Categoria"),
    q: str | None = Query(default=None, max_length=200, description="Cerca nel titolo e nel contenuto"),
    da: date | None = Query(default=None, description="Aggiornate da questa data (inclusa)"),
    a: date | None = Query(default=None, description="Aggiornate fino a questa data (inclusa)"),
    archived: bool | None = Query(default=None, description="true = solo archiviate, false = solo attive"),
    document_id: uuid.UUID | None = Query(default=None, description="Solo chat che hanno allegato il documento"),
    params: PageParams = Depends(page_params),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> Page[ConversationOut]:
    stmt = select(Conversation)
    if not principal.is_admin:
        stmt = stmt.where(Conversation.owner_id == principal.user_id)
    for t in normalize_tags(tag):
        stmt = stmt.where(
            exists().where(ConversationTag.conversation_id == Conversation.id, ConversationTag.tag == t)
        )
    if category:
        stmt = stmt.where(func.lower(Conversation.category) == category.strip().lower())
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Conversation.title.ilike(like),
                exists().where(Message.conversation_id == Conversation.id, Message.content.ilike(like)),
            )
        )
    if da:
        stmt = stmt.where(Conversation.updated_at >= datetime.combine(da, time.min, tzinfo=timezone.utc))
    if a:
        stmt = stmt.where(Conversation.updated_at <= datetime.combine(a, time.max, tzinfo=timezone.utc))
    if archived is not None:
        stmt = stmt.where(Conversation.archived == archived)
    if document_id:
        stmt = stmt.where(
            exists().where(
                ConversationDocument.conversation_id == Conversation.id,
                ConversationDocument.document_id == document_id,
            )
        )
    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = await session.scalars(
        stmt.order_by(Conversation.updated_at.desc()).offset(params.offset).limit(params.limit)
    )
    return Page.build([to_out(c) for c in rows], params, total)


@router.get("/conversations/categories", response_model=list[str], tags=["chat"], summary="Categorie usate")
async def list_categories(
    principal: Principal = Depends(get_principal), session: AsyncSession = Depends(get_session)
) -> list[str]:
    return await user_categories(session, principal.user_id, limit=100)


@router.post(
    "/conversations", response_model=ConversationOut, status_code=201, tags=["chat"], summary="Crea una chat"
)
async def create_conversation(
    body: ConversationCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> ConversationOut:
    doc_ids = await _validate_documents(body.document_ids, principal.user_id, principal)
    now = _now()
    conv = Conversation(
        owner_id=principal.user_id,
        title=(body.title or "").strip() or DEFAULT_TITLE,
        category=normalize_tag(body.category) if body.category else None,
        created_at=now,
        updated_at=now,
    )
    conv.tags = [ConversationTag(tag=t) for t in normalize_tags(body.tags)]
    conv.documents = [ConversationDocument(document_id=d, added_at=now) for d in doc_ids]
    session.add(conv)
    await session.commit()
    await session.refresh(conv)
    return to_out(conv)


@router.get("/conversations/{conv_id}", response_model=ConversationDetail, tags=["chat"], summary="Dettaglio")
async def get_conversation(
    conv_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> ConversationDetail:
    conv = await get_owned(session, conv_id, principal)
    count = await session.scalar(select(func.count()).where(Message.conversation_id == conv.id)) or 0
    docs: list[AttachedDocument] = []
    try:
        found = await rag.lookup_documents(documents_client, conv.document_ids)
    except ProblemError:
        found = None
    for doc_id in conv.document_ids:
        if found is None:
            docs.append(AttachedDocument(id=doc_id, title=str(doc_id)))
        elif str(doc_id) in found:
            d = found[str(doc_id)]
            docs.append(AttachedDocument(id=doc_id, title=d["title"], filename=d["filename"], status=d["status"]))
        else:
            docs.append(AttachedDocument(id=doc_id, title="Documento rimosso", removed=True))
    return ConversationDetail(**to_out(conv).model_dump(), documents=docs, message_count=count)


@router.patch(
    "/conversations/{conv_id}",
    response_model=ConversationOut,
    tags=["chat"],
    summary="Modifica titolo, tag, categoria, stato archiviato",
)
async def update_conversation(
    conv_id: uuid.UUID,
    body: ConversationUpdate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> ConversationOut:
    conv = await get_owned(session, conv_id, principal)
    data = body.model_dump(exclude_unset=True)
    if data.get("title"):
        conv.title = data["title"].strip()
    if "category" in data:
        conv.category = normalize_tag(data["category"]) if data["category"] else None
    if data.get("tags") is not None:
        _set_tags(conv, data["tags"])
    if data.get("archived") is not None:
        conv.archived = data["archived"]
    conv.updated_at = _now()
    await session.commit()
    await session.refresh(conv)
    return to_out(conv)


@router.delete("/conversations/{conv_id}", status_code=204, tags=["chat"], summary="Elimina una chat")
async def delete_conversation(
    conv_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> Response:
    conv = await get_owned(session, conv_id, principal)
    await session.delete(conv)
    await session.commit()
    return Response(status_code=204)


@router.put(
    "/conversations/{conv_id}/documents",
    response_model=ConversationOut,
    tags=["chat"],
    summary="Imposta i documenti allegati alla chat (RAG)",
)
async def set_documents(
    conv_id: uuid.UUID,
    body: DocumentsAttach,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> ConversationOut:
    conv = await get_owned(session, conv_id, principal)
    ids = await _validate_documents(body.document_ids, conv.owner_id, principal)
    _set_documents(conv, ids)
    conv.updated_at = _now()
    await session.commit()
    await session.refresh(conv)
    return to_out(conv)


@router.post(
    "/conversations/{conv_id}/suggest",
    response_model=ConversationSuggestion,
    tags=["chat"],
    summary="Titolo, categoria e tag proposti dall'AI (da confermare)",
)
async def suggest(
    conv_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> ConversationSuggestion:
    conv = await get_owned(session, conv_id, principal)
    return await suggest_for(session, ai_client, conv)


# ---------------------------------------------------------------------------------------- messaggi


async def _annotate_removed(messages: list[MessageOut]) -> None:
    ids = {
        uuid.UUID(str(s["document_id"]))
        for m in messages
        for s in m.sources
        if isinstance(s, dict) and s.get("document_id")
    }
    if not ids:
        return
    try:
        found = await rag.lookup_documents(documents_client, list(ids))
    except ProblemError:
        return
    for m in messages:
        for s in m.sources:
            if isinstance(s, dict) and s.get("document_id"):
                s["removed"] = str(s["document_id"]) not in found


@router.get(
    "/conversations/{conv_id}/messages",
    response_model=Page[MessageOut],
    tags=["chat"],
    summary="Storico messaggi paginato (dal più vecchio)",
)
async def list_messages(
    conv_id: uuid.UUID,
    params: PageParams = Depends(page_params),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> Page[MessageOut]:
    conv = await get_owned(session, conv_id, principal)
    total = await session.scalar(select(func.count()).where(Message.conversation_id == conv.id)) or 0
    rows = await session.scalars(
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.created_at, Message.id)
        .offset(params.offset)
        .limit(params.limit)
    )
    items = [MessageOut.model_validate(m) for m in rows]
    await _annotate_removed(items)
    return Page.build(items, params, total)


async def _save_assistant(
    conv_id: uuid.UUID, content: str, model: str | None, sources: list[dict[str, Any]]
) -> Message:
    async with db.sessionmaker() as s:
        msg = Message(
            conversation_id=conv_id, role="assistant", content=content, model=model, sources=sources, created_at=_now()
        )
        s.add(msg)
        conv = await s.get(Conversation, conv_id)
        if conv is not None:
            conv.updated_at = _now()
        await s.commit()
        await s.refresh(msg)
        return msg


@router.post(
    "/conversations/{conv_id}/messages",
    tags=["chat"],
    summary="Invia un messaggio (SSE se Accept: text/event-stream, altrimenti JSON)",
    responses={
        200: {
            "description": "Risposta completa (JSON) oppure stream SSE con eventi "
            "user_message, sources, token, done, error",
            "content": {"application/json": {"schema": ExchangeOut.model_json_schema()}, "text/event-stream": {}},
        }
    },
)
async def send_message(
    conv_id: uuid.UUID,
    body: MessageCreate,
    accept: str | None = Header(default=None),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
):  # type: ignore[no-untyped-def]
    conv = await get_owned(session, conv_id, principal)
    previous = list(
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(settings.history_messages)
        )
    )
    previous.reverse()
    history = [HistoryMessage(m.role, m.content) for m in previous]
    is_first_exchange = len(previous) == 0

    user_msg = Message(conversation_id=conv.id, role="user", content=body.content, sources=[], created_at=_now())
    session.add(user_msg)
    conv.updated_at = _now()
    await session.commit()
    await session.refresh(user_msg)
    user_out = MessageOut.model_validate(user_msg)
    document_ids, owner_id = conv.document_ids, conv.owner_id

    if wants_sse(accept):
        return StreamingResponse(
            _sse(conv.id, user_out, history, body.content, document_ids, owner_id, is_first_exchange),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    prepared = await rag.prepare(settings, ai_client, documents_client, history, body.content, document_ids, owner_id)
    parts: list[str] = []
    model: str | None = None
    try:
        async for ev in stream_tokens(ai_client, prepared.messages):
            if "token" in ev:
                parts.append(ev["token"])
            elif ev.get("done"):
                model = ev.get("model")
    except GenerationError as exc:
        raise ProblemError(503, f"Il modello non è disponibile: {exc}") from exc
    assistant = await _save_assistant(conv.id, "".join(parts), model, prepared.sources)
    return ExchangeOut(
        user_message=user_out,
        assistant_message=MessageOut.model_validate(assistant),
        suggest_title=is_first_exchange,
    )


async def _sse(
    conv_id: uuid.UUID,
    user_out: MessageOut,
    history: list[HistoryMessage],
    question: str,
    document_ids: list[uuid.UUID],
    owner_id: uuid.UUID,
    is_first_exchange: bool,
) -> AsyncIterator[bytes]:
    yield sse_event("user_message", user_out.model_dump(mode="json"))
    try:
        prepared = await rag.prepare(settings, ai_client, documents_client, history, question, document_ids, owner_id)
    except ProblemError as exc:
        yield sse_event("error", {"status": exc.status, "title": exc.title, "detail": exc.detail})
        return
    yield sse_event("sources", prepared.sources)

    parts: list[str] = []
    model: str | None = None
    saved = False
    try:
        async for ev in stream_tokens(ai_client, prepared.messages):
            if "token" in ev:
                parts.append(ev["token"])
                yield sse_event("token", {"content": ev["token"]})
            elif ev.get("done"):
                model = ev.get("model")
        assistant = await _save_assistant(conv_id, "".join(parts), model, prepared.sources)
        saved = True
        yield sse_event(
            "done",
            {
                "assistant_message": MessageOut.model_validate(assistant).model_dump(mode="json"),
                "suggest_title": is_first_exchange,
            },
        )
    except GenerationError as exc:
        yield sse_event("error", {"status": 503, "title": "Servizio non disponibile", "detail": str(exc)})
    finally:
        # Client disconnesso o errore a metà: conserva la risposta parziale
        if not saved and parts:
            partial = "".join(parts) + "\n\n[risposta interrotta]"
            try:
                await asyncio.shield(_save_assistant(conv_id, partial, model, prepared.sources))
            except Exception:  # noqa: BLE001
                log.exception("salvataggio della risposta parziale non riuscito")


# ---------------------------------------------------------------------------------------- interni


@router.get("/internal/tags", response_model=list[TagCount], tags=["interno"])
async def internal_tags(
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> list[TagCount]:
    stmt = (
        select(ConversationTag.tag, func.count())
        .join(Conversation, Conversation.id == ConversationTag.conversation_id)
        .group_by(ConversationTag.tag)
        .order_by(func.count().desc(), ConversationTag.tag)
        .limit(limit)
    )
    if not principal.is_admin:
        stmt = stmt.where(Conversation.owner_id == principal.user_id)
    if q:
        stmt = stmt.where(ConversationTag.tag.ilike(f"{q.strip().lower()}%"))
    rows = await session.execute(stmt)
    return [TagCount(tag=r[0], count=r[1]) for r in rows]
