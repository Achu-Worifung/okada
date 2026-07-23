"""File storage seam.

Uploaded files (rider verification documents, delivery proof photos) are
written through this small async interface, not directly to a backend, so the
store can change without touching callers. Paths handed back are *relative
keys* — never absolute paths or URLs — so stored rows stay backend-agnostic.

Azure Blob Storage is used when ``AZURE_STORAGE_CONNECTION_STRING`` is set;
otherwise files go to local disk (dev, tests, single-node fallback). The Azure
SDK is imported lazily so it is only a dependency where it is actually used.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Protocol

from app.core.config import Settings
from app.core.exceptions import NotFoundError, ValidationError


class FileStorage(Protocol):
    async def save(self, *, key: str, data: bytes) -> str:
        """Persist ``data`` under ``key`` and return the stored relative path."""
        ...

    async def load(self, path: str) -> bytes:
        """Read back the bytes at a previously stored path."""
        ...


class LocalFileStorage:
    """Stores files on the server's disk under a configured root.

    In Docker the root is a mounted volume, so uploads survive rebuilds. Disk
    I/O runs in a worker thread to keep the event loop responsive.
    """

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).resolve()

    def _resolve(self, key: str) -> Path:
        # Contain everything within the root — a stored key must never escape it.
        target = (self._root / key).resolve()
        if not target.is_relative_to(self._root):
            raise ValidationError("Invalid storage path.")
        return target

    async def save(self, *, key: str, data: bytes) -> str:
        target = self._resolve(key)

        def _write() -> None:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

        await asyncio.to_thread(_write)
        return key

    async def load(self, path: str) -> bytes:
        target = self._resolve(path)
        if not await asyncio.to_thread(target.is_file):
            raise NotFoundError("File not found.")
        return await asyncio.to_thread(target.read_bytes)


class AzureBlobStorage:
    """Stores files as blobs in an Azure Storage container.

    The container is created on first use if absent. The synchronous Azure SDK
    is called in a worker thread so network I/O never blocks the event loop.
    """

    def __init__(self, connection_string: str, container: str) -> None:
        self._connection_string = connection_string
        self._container = container
        self._ensured = False

    def _client(self):  # lazy import: only needed when Azure is configured
        from azure.storage.blob import BlobServiceClient

        service = BlobServiceClient.from_connection_string(self._connection_string)
        return service.get_container_client(self._container)

    def _save_sync(self, key: str, data: bytes) -> None:
        from azure.core.exceptions import ResourceExistsError

        container = self._client()
        if not self._ensured:
            try:
                container.create_container()
            except ResourceExistsError:
                pass
            self._ensured = True
        container.upload_blob(name=key, data=data, overwrite=True)

    def _load_sync(self, path: str) -> bytes:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return self._client().download_blob(path).readall()
        except ResourceNotFoundError as exc:
            raise NotFoundError("File not found.") from exc

    async def save(self, *, key: str, data: bytes) -> str:
        await asyncio.to_thread(self._save_sync, key, data)
        return key

    async def load(self, path: str) -> bytes:
        return await asyncio.to_thread(self._load_sync, path)


def build_file_storage(settings: Settings) -> FileStorage:
    """The active storage backend: Azure Blob when configured, else local disk."""
    if settings.azure_storage_connection_string:
        return AzureBlobStorage(
            settings.azure_storage_connection_string,
            settings.azure_storage_container,
        )
    return LocalFileStorage(settings.upload_dir)
