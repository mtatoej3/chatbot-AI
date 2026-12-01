import os

os.environ["LLM_FAKE"] = "true"
os.environ["EMBED_DIM"] = "64"

from fastapi.testclient import TestClient  # noqa: E402

from app.llm_client import FakeLLMClient, parse_json_loose  # noqa: E402
from app.main import app  # noqa: E402


def test_fake_embedding_is_deterministic_and_normalized():
    fake = FakeLLMClient(dim=64)
    a = fake._embed_one("contratto di fornitura")
    b = fake._embed_one("contratto di fornitura")
    assert a == b
    assert abs(sum(v * v for v in a) - 1.0) < 1e-9


def test_parse_json_loose_extracts_object():
    assert parse_json_loose('ecco: {"title": "X"} fine') == {"title": "X"}
    assert parse_json_loose("niente json") == {}


def test_embed_endpoint_returns_vectors():
    with TestClient(app) as client:
        r = client.post("/internal/embed", json={"texts": ["uno", "due"]})
        assert r.status_code == 200
        body = r.json()
        assert body["dimensions"] == 64
        assert len(body["embeddings"]) == 2


def test_RF04_chat_stream_ndjson():
    with TestClient(app) as client:
        r = client.post(
            "/internal/chat",
            json={"messages": [{"role": "user", "content": "ciao"}], "stream": True},
        )
        assert r.status_code == 200
        lines = [line for line in r.text.splitlines() if line]
        assert '"done": true' in lines[-1]
        assert any("token" in line for line in lines[:-1])


def test_RF12_suggest_conversation():
    with TestClient(app) as client:
        r = client.post(
            "/internal/suggest/conversation",
            json={"messages": [{"role": "user", "content": "contratto fornitura energia"}],
                  "user_tags": ["contratti"]},
        )
        assert r.status_code == 200
        assert r.json()["title"]


def test_models_requires_admin():
    with TestClient(app) as client:
        assert client.get("/models").status_code == 401
        r = client.get(
            "/models",
            headers={"X-User-Id": "00000000-0000-0000-0000-000000000001", "X-User-Role": "admin"},
        )
        assert r.status_code == 200
