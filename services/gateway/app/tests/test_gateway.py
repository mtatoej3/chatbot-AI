import os
import time
import uuid

os.environ.setdefault("JWT_SECRET", "test-secret")

import jwt  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.auth import Authenticator, required_scope  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import SlidingWindowLimiter  # noqa: E402
from app.routing import is_chat_message, resolve  # noqa: E402
from common.errors import ProblemError  # noqa: E402


def _token(kind: str = "access", role: str = "user", exp: int = 300) -> str:
    return jwt.encode(
        {"sub": str(uuid.uuid4()), "role": role, "type": kind, "exp": int(time.time()) + exp},
        "test-secret",
        algorithm="HS256",
    )


def test_resolve_routes_and_hides_internal():
    assert resolve("/conversations") == "chat"
    assert resolve("/conversations/abc/messages") == "chat"
    assert resolve("/documents/1/metadata/k") == "documents"
    assert resolve("/api-keys/1") == "auth"
    assert resolve("/internal/search") is None
    assert resolve("/documents/internal/x") is None
    assert resolve("/sconosciuto") is None


def test_chat_message_detection():
    assert is_chat_message("POST", "/conversations/1/messages")
    assert not is_chat_message("GET", "/conversations/1/messages")


def test_RNF08_sliding_window_limiter():
    lim = SlidingWindowLimiter(window_seconds=60)
    for i in range(3):
        assert lim.hit("k", 3, now=100 + i)[0]
    allowed, retry = lim.hit("k", 3, now=103)
    assert not allowed and retry > 0
    assert lim.hit("k", 3, now=161)[0]


def test_RF01_access_token_accepted_refresh_rejected():
    auth = Authenticator(get_settings(), None)  # type: ignore[arg-type]
    p = auth.decode_access_token(_token(role="admin"))
    assert p.is_admin
    with pytest.raises(ProblemError):
        auth.decode_access_token(_token(kind="refresh"))
    with pytest.raises(ProblemError):
        auth.decode_access_token(_token(exp=-10))


def test_scope_by_method():
    assert required_scope("GET") == "read"
    assert required_scope("PATCH") == "write"


def test_unauthenticated_request_gets_problem_details():
    with TestClient(app) as client:
        r = client.get("/api/v1/conversations")
        assert r.status_code == 401
        assert r.headers["content-type"].startswith("application/problem+json")
        assert r.json()["status"] == 401
        assert "X-Request-ID" in r.headers


def test_unknown_route_404():
    with TestClient(app) as client:
        r = client.get("/api/v1/nulla", headers={"Authorization": f"Bearer {_token()}"})
        assert r.status_code == 404
