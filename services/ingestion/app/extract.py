"""Estrazione del testo da PDF, DOCX, TXT, MD, CSV."""

from __future__ import annotations

from dataclasses import dataclass

from .retry import PermanentError


@dataclass(frozen=True)
class PageText:
    page: int | None
    text: str


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def extract_pdf(path: str) -> list[PageText]:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception as exc:  # noqa: BLE001
                raise PermanentError("PDF protetto da password") from exc
        pages = []
        for i, page in enumerate(reader.pages, start=1):
            txt = page.extract_text() or ""
            if txt.strip():
                pages.append(PageText(i, txt))
    except PermanentError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as exc:
        raise PermanentError(f"PDF corrotto o non leggibile: {exc.__class__.__name__}") from exc
    if not pages:
        raise PermanentError("Il PDF non contiene testo estraibile (documento scansionato? OCR non supportato)")
    return pages


def extract_docx(path: str) -> list[PageText]:
    import zipfile

    from docx import Document
    from docx.opc.exceptions import PackageNotFoundError

    try:
        doc = Document(path)
    except (PackageNotFoundError, zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise PermanentError(f"DOCX corrotto o non leggibile: {exc.__class__.__name__}") from exc
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    text = "\n".join(parts)
    if not text.strip():
        raise PermanentError("Il DOCX non contiene testo")
    return [PageText(None, text)]


def extract_text_file(path: str) -> list[PageText]:
    with open(path, "rb") as fh:
        text = _decode(fh.read())
    if not text.strip():
        raise PermanentError("Il file non contiene testo")
    return [PageText(None, text)]


def extract(path: str, extension: str) -> list[PageText]:
    ext = extension.lower()
    try:
        if ext == "pdf":
            return extract_pdf(path)
        if ext == "docx":
            return extract_docx(path)
        if ext in ("txt", "md", "csv"):
            return extract_text_file(path)
    except FileNotFoundError as exc:
        raise PermanentError("File non trovato nell'archivio") from exc
    raise PermanentError(f"Formato non supportato: {extension}")
