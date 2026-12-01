import os
import uuid

os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://u:p@localhost:1/none")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.api_keys import normalize_scopes  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.jwt import TokenError, create_access_token, create_refresh_token, decode_token  # noqa: E402
from app.main import app  # noqa: E402
from app.passwords import hash_password, verify_password  # noqa: E402
from common.security import hash_api_key, verify_api_key  # noqa: E402

settings = get_settings()


def test_RNF04_password_hash_argon2():
    h = hash_password("una-password-lunga")
    assert h.startswith("$argon2")
    assert verify_password("una-password-lunga", h)
    assert not verify_password("sbagliata", h)


def test_RF01_access_and_refresh_tokens():
    uid = uuid.uuid4()
    access = create_access_token(settings, uid, "admin", "a@example.com")
    refresh = create_refresh_token(settings, uid)
    assert decode_token(settings, access, "access")["role"] == "admin"
    assert decode_token(settings, refresh, "refresh")["sub"] == str(uid)
    with pytest.raises(TokenError):
        decode_token(settings, refresh, "access")


def test_RF03_api_key_hash_only():
    key = "pak_esempio"
    h = hash_api_key(key)
    assert key not in h and len(h) == 64
    assert verify_api_key(key, h)


def test_RF03_scopes_validation():
    assert normalize_scopes(["write", "read", "read"]) == ["read", "write"]
    with pytest.raises(ValueError):
        normalize_scopes(["admin"])
    with pytest.raises(ValueError):
        normalize_scopes([])


def test_RF03_api_keys_require_admin():
    with TestClient(app) as client:
        r = client.get("/api-keys", headers={"X-User-Id": str(uuid.uuid4()), "X-User-Role": "user"})
        assert r.status_code == 403
        assert r.json()["title"]


def test_users_endpoint_requires_identity():
    with TestClient(app) as client:
        assert client.get("/users").status_code == 401
