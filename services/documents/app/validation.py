"""Validazione degli upload: tipo MIME reale, estensione, dimensione, nome file (RNF-06)."""

from __future__ import annotations

import io
import os
import re
import unicodedata
import zipfile
from dataclasses import dataclass

ALLOWED: dict[str, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain",
    "md": "text/markdown",
    "csv": "text/csv",
}
TEXT_EXTENSIONS = {"txt", "md", "csv"}

# Firme di formati binari che non devono mai passare per testo
_BINARY_SIGNATURES = (
    b"%PDF-",
    b"PK\x03\x04",
    b"\x7fELF",
    b"MZ",
    b"\x89PNG",
    b"\xff\xd8\xff",
    b"GIF8",
    b"\xd0\xcf\x11\xe0",  # OLE (doc/xls)
    b"Rar!",
    b"\x1f\x8b",  # gzip
    b"7z\xbc\xaf",
)


class UploadRejected(ValueError):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


@dataclass(frozen=True)
class FileCheck:
    extension: str
    mime_type: str


def sanitize_filename(name: str | None, max_length: int = 150) -> str:
    """Rimuove percorsi, caratteri di controllo e simboli pericolosi dal nome file."""
    raw = (name or "").replace("\\", "/").split("/")[-1]
    raw = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode("ascii")
    raw = re.sub(r"[^A-Za-z0-9._ -]+", "_", raw).strip(" .")
    raw = re.sub(r"\s+", " ", raw)
    raw = re.sub(r"_+", "_", raw)
    if not raw or raw.startswith("."):
        raw = "file" + raw
    stem, ext = os.path.splitext(raw)
    if len(raw) > max_length:
        raw = stem[: max_length - len(ext)] + ext
    return raw


def extension_of(filename: str) -> str:
    _, ext = os.path.splitext(filename)
    return ext.lower().lstrip(".")


def check_extension(filename: str) -> str:
    ext = extension_of(filename)
    if ext not in ALLOWED:
        allowed = ", ".join(e.upper() for e in ALLOWED)
        raise UploadRejected(415, f"Estensione '.{ext or '?'}' non ammessa. Formati supportati: {allowed}")
    return ext


def check_size(size: int, max_bytes: int) -> None:
    if size == 0:
        raise UploadRejected(422, "Il file è vuoto")
    if size > max_bytes:
        raise UploadRejected(413, f"Il file supera la dimensione massima di {max_bytes // (1024 * 1024)} MB")


def _looks_like_text(head: bytes) -> bool:
    if b"\x00" in head:
        return False
    if any(head.startswith(sig) for sig in _BINARY_SIGNATURES):
        return False
    sample = head[:4096]
    for enc in ("utf-8", "cp1252"):
        try:
            text = sample.decode(enc)
        except UnicodeDecodeError:
            # una sequenza UTF-8 può essere troncata a fine campione
            if enc == "utf-8":
                try:
                    text = sample[:-3].decode(enc)
                except UnicodeDecodeError:
                    continue
            else:
                continue
        controls = sum(1 for c in text if ord(c) < 32 and c not in "\r\n\t\f")
        return controls <= max(1, len(text) // 100)
    return False


def _is_docx(path: str) -> bool:
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
    except (zipfile.BadZipFile, OSError):
        return False
    return "word/document.xml" in names and "[Content_Types].xml" in names


def detect_mime(path: str, head: bytes) -> str | None:
    """Determina il tipo reale dal contenuto, ignorando nome ed header del client."""
    if head.startswith(b"%PDF-"):
        return ALLOWED["pdf"]
    if head.startswith(b"PK\x03\x04"):
        return ALLOWED["docx"] if _is_docx(path) else "application/zip"
    if _looks_like_text(head):
        return "text/plain"
    return None


def validate_content(path: str, extension: str) -> FileCheck:
    with open(path, "rb") as fh:
        head = fh.read(8192)
    mime = detect_mime(path, head)
    expected = ALLOWED[extension]
    if extension in TEXT_EXTENSIONS:
        if mime != "text/plain":
            raise UploadRejected(415, f"Il contenuto del file non corrisponde all'estensione .{extension}")
        return FileCheck(extension, expected)
    if mime != expected:
        raise UploadRejected(415, f"Il contenuto del file non corrisponde all'estensione .{extension}")
    return FileCheck(extension, expected)


def validate_bytes(data: bytes, extension: str) -> FileCheck:
    """Variante in memoria usata nei test."""
    import tempfile

    with tempfile.NamedTemporaryFile(delete=False) as tmp:
        tmp.write(data)
        path = tmp.name
    try:
        return validate_content(path, extension)
    finally:
        os.unlink(path)


def make_docx_bytes(text: str = "Contenuto di prova") -> bytes:
    """Genera un DOCX minimo valido (usato nei test)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>",
        )
    return buf.getvalue()
