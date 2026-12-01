import io
import zipfile

import pytest

from app.chunking import chunk_pages, estimate_tokens
from app.extract import PageText, extract
from app.retry import PermanentError, RetryExhausted, with_retry


def _words(n: int, prefix: str = "parola") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


def test_chunking_respects_size_and_overlap():
    chunks = chunk_pages([PageText(None, _words(2000))], chunk_tokens=800, overlap_tokens=100)
    assert len(chunks) > 1
    for c in chunks:
        assert c.token_count <= 800 + 2
    first = chunks[0].content.split()
    second = chunks[1].content.split()
    overlap = set(first) & set(second)
    assert 60 <= len(overlap) <= 90  # ~100 token di sovrapposizione
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_chunking_tracks_pages():
    pages = [PageText(1, _words(700, "a")), PageText(2, _words(700, "b"))]
    chunks = chunk_pages(pages, 800, 100)
    assert chunks[0].page == 1
    assert chunks[-1].page == 2


def test_chunking_short_text_single_chunk():
    chunks = chunk_pages([PageText(None, "Testo breve.\nSeconda riga.")])
    assert len(chunks) == 1
    assert "Seconda riga." in chunks[0].content
    assert estimate_tokens("uno due tre") == 4


def test_chunking_invalid_overlap():
    with pytest.raises(ValueError):
        chunk_pages([PageText(None, "x")], 100, 100)


def test_extract_text_and_csv(tmp_path):
    p = tmp_path / "a.csv"
    p.write_bytes("nome;città\nMario;Roma\n".encode("cp1252"))
    pages = extract(str(p), "csv")
    assert "città" in pages[0].text


def test_extract_docx(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>",
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
            'officeDocument" Target="word/document.xml"/></Relationships>',
        )
        zf.writestr(
            "word/document.xml",
            '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:p><w:r><w:t>Clausola di riservatezza</w:t></w:r></w:p></w:body></w:document>",
        )
    p = tmp_path / "a.docx"
    p.write_bytes(buf.getvalue())
    assert "riservatezza" in extract(str(p), "docx")[0].text


def test_RF15_corrupted_pdf_is_permanent_error(tmp_path):
    p = tmp_path / "rotto.pdf"
    p.write_bytes(b"%PDF-1.4\nquesto non e' un pdf valido")
    with pytest.raises(PermanentError):
        extract(str(p), "pdf")


async def test_RNF10_retry_three_attempts_then_fail():
    calls = []

    async def failing():
        calls.append(1)
        raise ConnectionError("ollama spento")

    async def no_sleep(_):
        return None

    with pytest.raises(RetryExhausted) as exc:
        await with_retry(failing, attempts=3, base_delay=0, sleep=no_sleep)
    assert len(calls) == 3
    assert "ollama spento" in str(exc.value)


async def test_retry_succeeds_after_transient_failure():
    state = {"n": 0}

    async def flaky():
        state["n"] += 1
        if state["n"] < 2:
            raise TimeoutError()
        return "ok"

    async def no_sleep(_):
        return None

    assert await with_retry(flaky, attempts=3, base_delay=0, sleep=no_sleep) == "ok"


async def test_permanent_error_not_retried():
    calls = []

    async def broken():
        calls.append(1)
        raise PermanentError("file corrotto")

    with pytest.raises(PermanentError):
        await with_retry(broken, attempts=3, base_delay=0)
    assert len(calls) == 1
