"""File storage seam.

Uploaded files (rider verification documents, delivery proof photos) are
written through this small async interface, not directly to a backend, so the
store can change without touching callers. Paths handed back are *relative
keys* — never absolute paths or URLs — so stored rows stay backend-agnostic.

DigitalOcean Spaces is used when ``SPACES_*`` is configured, Azure Blob Storage
when ``AZURE_STORAGE_CONNECTION_STRING`` is set; otherwise files go to local
disk (dev, tests, single-node fallback). Both cloud SDKs are imported lazily so
neither is a hard dependency of a process that does not use it.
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


class SpacesStorage:
    """Stores files as objects in a DigitalOcean Space (or any S3-compatible bucket).

    Spaces speaks the S3 API, so this is a plain boto3 client pointed at a
    DigitalOcean endpoint. The bucket is *not* created here: making one is a
    one-time provisioning step that needs different credentials than uploading
    does, and a deploy that quietly creates a second bucket because of a typo in
    the name is worse than one that fails.

    boto3 is synchronous, so every call runs in a worker thread and never blocks
    the event loop — same shape as :class:`AzureBlobStorage`.
    """

    def __init__(
        self,
        *,
        endpoint_url: str,
        region: str,
        bucket: str,
        access_key_id: str,
        secret_access_key: str,
    ) -> None:
        self._endpoint_url = endpoint_url
        self._region = region
        self._bucket = bucket
        self._access_key_id = access_key_id
        self._secret_access_key = secret_access_key
        self._cached_client = None
        # Same reasoning as the Azure backend: prove the SDK is importable while
        # we are still starting up, rather than on the first upload days later.
        # No network call — this says nothing about whether the bucket exists.
        self._require_sdk()

    @staticmethod
    def _require_sdk() -> None:
        try:
            import boto3  # noqa: F401
        except ImportError as exc:  # pragma: no cover - packaging fault
            raise StorageNotConfiguredError(
                "Spaces storage is configured but boto3 is not installed. "
                "Rebuild the image from backend/pyproject.toml."
            ) from exc

    def _client(self):  # lazy import: only needed when Spaces is configured
        # boto3 clients are thread-safe and hold a connection pool, so build one
        # and keep it rather than reconnecting on every upload.
        if self._cached_client is None:
            import boto3

            self._cached_client = boto3.client(
                "s3",
                endpoint_url=self._endpoint_url,
                region_name=self._region,
                aws_access_key_id=self._access_key_id,
                aws_secret_access_key=self._secret_access_key,
            )
        return self._cached_client

    def _save_sync(self, key: str, data: bytes) -> None:
        from botocore.exceptions import ClientError

        try:
            self._client().put_object(Bucket=self._bucket, Key=key, Body=data)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"NoSuchBucket", "AccessDenied", "InvalidAccessKeyId"}:
                # Misconfiguration, not a bad request. Say which bucket, because
                # whoever reads this is looking at a deploy log, not this file.
                raise StorageNotConfiguredError(
                    f"Cannot write to Space '{self._bucket}' at "
                    f"{self._endpoint_url} ({code}). Check SPACES_BUCKET, the "
                    "access key, and that the bucket exists."
                ) from exc
            raise

    def _load_sync(self, path: str) -> bytes:
        from botocore.exceptions import ClientError

        try:
            response = self._client().get_object(Bucket=self._bucket, Key=path)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"NoSuchKey", "404"}:
                raise NotFoundError("File not found.") from exc
            raise
        return response["Body"].read()

    async def save(self, *, key: str, data: bytes) -> str:
        await asyncio.to_thread(self._save_sync, key, data)
        return key

    async def load(self, path: str) -> bytes:
        return await asyncio.to_thread(self._load_sync, path)


def build_file_storage(settings: Settings) -> FileStorage:
    """The active storage backend: Spaces or Azure Blob when configured, else disk.

    Production never falls back. The disk under a container is ephemeral — the
    next deploy replaces the container and takes the directory with it — so a
    silent fall back would accept rider documents and proof-of-delivery photos,
    report success, and lose them at the next release. Nobody finds out until
    someone opens a verification record and the document is gone, by which time
    the upload cannot be asked for again.

    So a production process with no object store configured refuses to start
    rather than storing anything it cannot keep. Development and tests still get
    local disk, which is what makes them runnable with no cloud account at all.

    Spaces is checked first: it is the deployed configuration, and preferring it
    means a box that still carries a stale Azure connection string in its
    environment cannot quietly keep writing to the old account.
    """
    if settings.spaces_configured:
        return SpacesStorage(
            # Narrowed by spaces_configured, which requires all three.
            endpoint_url=settings.spaces_endpoint_url,  # type: ignore[arg-type]
            region=settings.spaces_region,
            bucket=settings.spaces_bucket,
            access_key_id=settings.spaces_access_key_id,  # type: ignore[arg-type]
            secret_access_key=settings.spaces_secret_access_key,  # type: ignore[arg-type]
        )
    if settings.azure_storage_connection_string:
        return AzureBlobStorage(
            settings.azure_storage_connection_string,
            settings.azure_storage_container,
        )
    if settings.is_production:
        raise StorageNotConfiguredError(
            "No object store is configured. In production, uploads would be "
            "written to the container's local disk, which is destroyed on the "
            "next deploy. Set SPACES_ENDPOINT_URL, SPACES_ACCESS_KEY_ID and "
            "SPACES_SECRET_ACCESS_KEY (DigitalOcean Spaces), or "
            "AZURE_STORAGE_CONNECTION_STRING (Azure Blob) — see "
            "docs/DEPLOYMENT.md — or run with ENVIRONMENT != production."
        )
    return LocalFileStorage(settings.upload_dir)
