"""Salvataggio dei file sul volume, calcolo sha256, rimozione."""

from __future__ import annotations

import hashlib
import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from starlette.datastructures import UploadFile

from .validation import UploadRejected

CHUNK = 1024 * 1024


@dataclass(frozen=True)
class StoredFile:
    relative_path: str
    absolute_path: str
    size: int
    sha256: str


class FileStorage:
    def __init__(self, root: str) -> None:
        self.root = Path(root)

    def _abs(self, relative: str) -> Path:
        path = (self.root / relative).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError("percorso fuori dal volume dei file")
        return path

    async def save(self, doc_id: uuid.UUID, filename: str, upload: UploadFile, max_bytes: int) -> StoredFile:
        relative = f"{doc_id}/{filename}"
        dest = self._abs(relative)
        dest.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        size = 0
        try:
            with open(dest, "wb") as out:
                while True:
                    block = await upload.read(CHUNK)
                    if not block:
                        break
                    size += len(block)
                    if size > max_bytes:
                        raise UploadRejected(
                            413, f"Il file supera la dimensione massima di {max_bytes // CHUNK} MB"
                        )
                    digest.update(block)
                    out.write(block)
        except BaseException:
            self.delete_dir(doc_id)
            raise
        return StoredFile(relative, str(dest), size, digest.hexdigest())

    def path(self, relative: str) -> Path:
        return self._abs(relative)

    def delete_dir(self, doc_id: uuid.UUID) -> None:
        target = self.root / str(doc_id)
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)

    def writable(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        probe = self.root / ".probe"
        probe.write_text("ok")
        os.unlink(probe)
