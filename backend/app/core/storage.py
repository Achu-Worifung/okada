"""File storage seam.

Rider verification documents (and any future uploads) are written through this
small interface, not directly to disk, so the local-disk backend used in dev
and the single-node deployment can be swapped for S3/R2 in production without
touching callers. Paths handed back are *relative keys* — never absolute paths
or URLs — so stored rows stay backend-agnostic.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from app.core.config import Settings
from app.core.exceptions import NotFoundError, ValidationError


class FileStorage(Protocol):
    def save(self, *, key: str, data: bytes) -> str:
        """Persist ``data`` under ``key`` and return the stored relative path."""
        ...

    def load(self, path: str) -> bytes:
        """Read back the bytes at a previously stored path."""
        ...


class LocalFileStorage:
    """Stores files on the API server's disk under a configured root.

    In Docker the root is a mounted volume, so uploads survive rebuilds.
    """

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).resolve()

    def _resolve(self, key: str) -> Path:
        # Contain everything within the root — a stored key must never escape it.
        target = (self._root / key).resolve()
        if not target.is_relative_to(self._root):
            raise ValidationError("Invalid storage path.")
        return target

    def save(self, *, key: str, data: bytes) -> str:
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key

    def load(self, path: str) -> bytes:
        target = self._resolve(path)
        if not target.is_file():
            raise NotFoundError("File not found.")
        return target.read_bytes()


def build_file_storage(settings: Settings) -> FileStorage:
    """The active storage backend. Local disk today; swap here for S3 later."""
    return LocalFileStorage(settings.upload_dir)
