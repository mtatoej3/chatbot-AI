import json
import os
import uuid

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://u:p@localhost:1/none")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from app.api.schemas import ConversationUpdate  # noqa: E402
from app.main import app  # noqa: E402
from app.prompt import (  # noqa: E402
    HistoryMessage,
    RetrievedChunk,
    build_messages,
    format_context,
    sources_from_chunks,
    trim_history,
)
from app.streaming import sse_event, wants_sse  # noqa: E402

USER = {"X-User-Id": str(uuid.uuid4()), "X-User-Role": "user"}


def _chunk(i: int, page: int | None = 2) -> RetrievedChunk:
    return RetrievedChunk(
        document_id=str(uuid.uuid4()),
        document_title=f"Contratto {i}",
        filename=f"contratto{i}.pdf",
        chunk_id=str(uuid.uuid4()),
        chunk_index=i,
        page=page,
        content=f"La penale per ritardo è pari al {i}% del valore.",
        score=0.9,
    )


def test_RF07_history_is_passed_to_model():
    history = [HistoryMessage("user", "Ciao"), HistoryMessage("assistant", "Ciao! Come posso aiutarti?")]
    msgs = build_messages("SYS", history, "E quindi?", [])
    assert msgs[0] == {"role": "system", "content": "SYS"}
    assert msgs[1]["content"] == "Ciao"
    assert msgs[2]["role"] == "assistant"
    assert msgs[-1] == {"role": "user", "content": "E quindi?"}


def test_RF10_chunks_are_cited_in_prompt_and_sources():
    chunks = [_chunk(1), _chunk(2, page=None)]
    msgs = build_messages("SYS", [], "Qual è la penale?", chunks)
    context = msgs[1]["content"]
    assert "[Fonte 1]" in context and "[Fonte 2]" in context
    assert "pagina 2" in context
    sources = sources_from_chunks(chunks)
    assert sources[0]["ref"] == 1
    assert sources[0]["document_id"] == chunks[0].document_id
    assert sources[0]["chunk_id"] == chunks[0].chunk_id


def test_trim_history_respects_limits():
    history = [HistoryMessage("user" if i % 2 == 0 else "assistant", "x" * 100) for i in range(50)]
    assert len(trim_history(history, 20, 100_000)) == 20
    assert len(trim_history(history, 20, 350)) == 3
    assert trim_history([HistoryMessage("system", "s")], 10, 100) == []


def test_format_context_empty():
    assert format_context([]) == ""


def test_RF05_sse_event_format():
    raw = sse_event("token", {"content": "ciao\nmondo"}).decode()
    assert raw.startswith("event: token\n")
    assert raw.endswith("\n\n")
    data = "".join(line[6:] for line in raw.splitlines() if line.startswith("data: "))
    assert json.loads(data) == {"content": "ciao\nmondo"}
    assert wants_sse("text/event-stream")
    assert not wants_sse("application/json")
    assert not wants_sse(None)


@pytest.mark.parametrize("field", ["created_at", "created_by", "owner_id"])
def test_conversation_update_rejects_immutable(field):
    with pytest.raises(ValidationError):
        ConversationUpdate.model_validate({field: "x"})


def test_patch_conversation_created_at_returns_422():
    with TestClient(app) as client:
        r = client.patch(
            f"/conversations/{uuid.uuid4()}", json={"created_at": "2020-01-01T00:00:00Z"}, headers=USER
        )
        assert r.status_code == 422
        assert "non sono modificabili" in r.json()["detail"]


def test_RF02_requires_identity():
    with TestClient(app) as client:
        assert client.get("/conversations").status_code == 401
