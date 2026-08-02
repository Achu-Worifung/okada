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


class StorageNotConfiguredError(RuntimeError):
    """Raised when the only available store would silently discard uploads.

    Deliberately not an :class:`~app.core.exceptions.AppError`: this is a
    deployment fault, not something a request did wrong, and it should stop the
    process at boot rather than turn into a status code someone might retry.
    """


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
        # Prove the SDK is importable while we are still starting up. It is a
        # declared dependency, so this only fires on a broken image — but the
        # alternative is a process that boots, logs that it is using Azure, and
        # discovers otherwise on the first upload days later. No network here:
        # importing says nothing about whether the account is reachable.
        self._require_sdk()

    @staticmethod
    def _require_sdk() -> None:
        try:
            import azure.storage.blob  # noqa: F401
        except ImportError as exc:  # pragma: no cover - packaging fault
            raise StorageNotConfiguredError(
                "Azure Blob storage is configured but azure-storage-blob is not "
                "installed. Rebuild the image from backend/pyproject.toml."
            ) from exc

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
    """The active storage backend: Azure Blob when configured, else local disk.

    Production never falls back. The disk under a container is ephemeral — the
    next deploy replaces the container and takes the directory with it — so a
    silent fall back would accept rider documents and proof-of-delivery photos,
    report success, and lose them at the next release. Nobody finds out until
    someone opens a verification record and the document is gone, by which time
    the upload cannot be asked for again.

    So a production process without ``AZURE_STORAGE_CONNECTION_STRING`` refuses
    to start rather than storing anything it cannot keep. Development and tests
    still get local disk, which is what makes them runnable with no cloud
    account at all.
    """
    if settings.azure_storage_connection_string:
        return AzureBlobStorage(
            settings.azure_storage_connection_string,
            settings.azure_storage_container,
        )
    if settings.is_production:
        raise StorageNotConfiguredError(
            "AZURE_STORAGE_CONNECTION_STRING is not set. In production, uploads "
            "would be written to the container's local disk, which is destroyed "
            "on the next deploy. Set the connection string (see "
            "docs/DEPLOYMENT.md §4), or run with ENVIRONMENT != production."
        )
    return LocalFileStorage(settings.upload_dir)
