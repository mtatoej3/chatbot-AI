import os
import uuid

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://u:p@localhost:1/none")
os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost:1/")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from app.main import app  # noqa: E402
from app.metadata import DocumentUpdate, MetadataIn, validate_key  # noqa: E402
from app.search import vector_literal  # noqa: E402
from app.validation import (  # noqa: E402
    UploadRejected,
    check_extension,
    check_size,
    make_docx_bytes,
    sanitize_filename,
    validate_bytes,
)

USER = {"X-User-Id": str(uuid.uuid4()), "X-User-Role": "user"}


# ------------------------------------------------------------------ RF-21 / RF-22


@pytest.mark.parametrize("field", ["uploaded_by", "created_at", "created_by"])
def test_RF22_document_update_rejects_immutable_fields(field):
    with pytest.raises(ValidationError) as exc:
        DocumentUpdate.model_validate({"title": "x", field: "2020-01-01"})
    assert "non sono modificabili" in str(exc.value)


def test_RF22_patch_with_immutable_field_returns_422_before_db():
    with TestClient(app) as client:
        r = client.patch(
            f"/documents/{uuid.uuid4()}",
            json={"title": "nuovo", "uploaded_by": str(uuid.uuid4())},
            headers=USER,
        )
        assert r.status_code == 422
        body = r.json()
        assert body["status"] == 422
        assert "uploaded_by" in body["detail"] and "non sono modificabili" in body["detail"]


def test_RF22_patch_created_at_returns_422():
    with TestClient(app) as client:
        r = client.patch(f"/documents/{uuid.uuid4()}", json={"created_at": "2020-01-01T00:00:00Z"}, headers=USER)
        assert r.status_code == 422


def test_RF20_document_update_accepts_descriptive_fields():
    upd = DocumentUpdate.model_validate({"title": "T", "description": "D", "tags": ["A"]})
    assert upd.title == "T"


def test_RF21_metadata_key_cannot_shadow_system_fields():
    with pytest.raises(ValueError):
        validate_key("uploaded_by")
    with pytest.raises(ValidationError):
        MetadataIn.model_validate({"key": "created_at", "value": "x"})
    assert validate_key("cliente") == "cliente"


def test_metadata_key_format():
    for bad in ("", "con spazio", "-inizio", "x" * 65):
        with pytest.raises(ValueError):
            validate_key(bad)


# ------------------------------------------------------------------ RNF-06


def test_RNF06_sanitize_filename():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("C:\\temp\\fattura àè.pdf") == "fattura ae.pdf"
    assert sanitize_filename("<script>.txt") == "_script_.txt"
    assert not sanitize_filename(".bashrc").startswith(".")
    assert sanitize_filename("...") == "file"
    assert len(sanitize_filename("a" * 300 + ".pdf")) <= 150


def test_RNF06_extension_whitelist():
    assert check_extension("doc.PDF") == "pdf"
    with pytest.raises(UploadRejected) as exc:
        check_extension("virus.exe")
    assert exc.value.status == 415


def test_RNF06_size_limit():
    check_size(10, 100)
    with pytest.raises(UploadRejected):
        check_size(101, 100)
    with pytest.raises(UploadRejected):
        check_size(0, 100)


def test_RNF06_real_mime_detection():
    assert validate_bytes(b"%PDF-1.7\n...", "pdf").mime_type == "application/pdf"
    assert validate_bytes(make_docx_bytes(), "docx").extension == "docx"
    assert validate_bytes("colonna;valore\nà;1\n".encode(), "csv").mime_type == "text/csv"
    assert validate_bytes("# Titolo\n".encode("cp1252"), "md").extension == "md"


@pytest.mark.parametrize(
    "data,ext",
    [
        (b"MZ\x90\x00binario", "pdf"),  # eseguibile rinominato in .pdf
        (b"%PDF-1.4 finto", "txt"),  # pdf rinominato in .txt
        (b"PK\x03\x04non-un-docx", "docx"),  # zip qualsiasi rinominato in .docx
        (b"\x00\x01\x02\x03", "txt"),  # binario
    ],
)
def test_RNF06_renamed_or_malicious_files_rejected(data, ext):
    with pytest.raises(UploadRejected):
        validate_bytes(data, ext)


def test_vector_literal():
    assert vector_literal([0.5, 1.0, -2.0]) == "[0.5,1,-2]"


def test_RNF07_requests_without_identity_are_rejected():
    with TestClient(app) as client:
        assert client.get("/documents").status_code == 401
