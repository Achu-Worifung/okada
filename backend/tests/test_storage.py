"""The upload store, and the production rule that stops it losing files.

Container filesystems do not survive a deploy, so "no Azure configured" means
something very different in production than it does on a laptop. These pin that
difference down, because the failure it prevents is silent: uploads succeed,
report success, and are gone at the next release.
"""
from __future__ import annotations

import pytest

from app.core.config import Settings
from app.core.storage import (
    AzureBlobStorage,
    LocalFileStorage,
    StorageNotConfiguredError,
    build_file_storage,
)

_AZURE_CONNECTION = (
    "DefaultEndpointsProtocol=https;AccountName=okadadropfiles;"
    "AccountKey=Zm9vYmFy;EndpointSuffix=core.windows.net"
)


def _settings(**overrides) -> Settings:
    return Settings(**overrides)


def test_azure_is_used_whenever_it_is_configured() -> None:
    storage = build_file_storage(
        _settings(
            environment="production",
            azure_storage_connection_string=_AZURE_CONNECTION,
            azure_storage_container="soma-uploads",
        )
    )
    assert isinstance(storage, AzureBlobStorage)


def test_development_still_falls_back_to_disk(tmp_path) -> None:
    """No cloud account needed to run the thing locally."""
    storage = build_file_storage(
        _settings(environment="development", upload_dir=str(tmp_path))
    )
    assert isinstance(storage, LocalFileStorage)


def test_production_without_azure_refuses_to_start() -> None:
    """The whole point: a production process with nowhere durable to put a file
    must fail loudly rather than write to a disk the next deploy destroys."""
    with pytest.raises(StorageNotConfiguredError) as caught:
        build_file_storage(
            _settings(environment="production", azure_storage_connection_string=None)
        )
    # The message has to name the variable — this fires during a deploy, and
    # whoever reads it is not looking at this file.
    assert "AZURE_STORAGE_CONNECTION_STRING" in str(caught.value)


def test_an_empty_connection_string_counts_as_unset() -> None:
    """An env var set to "" is the shape a broken deploy actually takes."""
    with pytest.raises(StorageNotConfiguredError):
        build_file_storage(
            _settings(environment="production", azure_storage_connection_string="")
        )


async def test_local_storage_round_trips(tmp_path) -> None:
    storage = LocalFileStorage(tmp_path)
    key = await storage.save(key="riders/abc/licence.jpg", data=b"bytes")
    assert key == "riders/abc/licence.jpg"
    assert await storage.load(key) == b"bytes"


async def test_local_storage_refuses_to_escape_its_root(tmp_path) -> None:
    """A stored key is attacker-influenced; it must not reach up out of the root."""
    from app.core.exceptions import ValidationError

    storage = LocalFileStorage(tmp_path)
    with pytest.raises(ValidationError):
        await storage.save(key="../../etc/passwd", data=b"nope")
