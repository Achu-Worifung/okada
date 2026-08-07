"""The upload store, and the production rule that stops it losing files.

Container filesystems do not survive a deploy, so "no Azure configured" means
something very different in production than it does on a laptop. These pin that
difference down, because the failure it prevents is silent: uploads succeed,
report success, and are gone at the next release.
"""
from __future__ import annotations

import io

import pytest

from app.core.config import Settings
from app.core.storage import (
    AzureBlobStorage,
    LocalFileStorage,
    SpacesStorage,
    StorageNotConfiguredError,
    build_file_storage,
)

_AZURE_CONNECTION = (
    "DefaultEndpointsProtocol=https;AccountName=okadadropfiles;"
    "AccountKey=Zm9vYmFy;EndpointSuffix=core.windows.net"
)

_SPACES = {
    "spaces_endpoint_url": "https://fra1.digitaloceanspaces.com",
    "spaces_access_key_id": "DO00EXAMPLE",
    "spaces_secret_access_key": "s3cret",
    "spaces_bucket": "okadadrop-uploads",
}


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


def test_spaces_is_used_whenever_it_is_configured() -> None:
    storage = build_file_storage(_settings(environment="production", **_SPACES))
    assert isinstance(storage, SpacesStorage)


def test_spaces_wins_over_a_leftover_azure_connection_string() -> None:
    """A box carrying both must not keep writing to the store we moved off.

    Half-migrated environments are normal; uploads landing in the old account
    while everyone reads the new one is not something anyone would notice.
    """
    storage = build_file_storage(
        _settings(
            environment="production",
            azure_storage_connection_string=_AZURE_CONNECTION,
            **_SPACES,
        )
    )
    assert isinstance(storage, SpacesStorage)


@pytest.mark.parametrize(
    "missing",
    ["spaces_endpoint_url", "spaces_access_key_id", "spaces_secret_access_key"],
)
def test_partly_configured_spaces_does_not_count_as_configured(missing: str) -> None:
    """An endpoint with no key uploads nothing — it just fails later, in prod.

    Each of the three is load-bearing, so dropping any one has to fail at boot
    like configuring none of them does.
    """
    incomplete = {**_SPACES, missing: None}
    with pytest.raises(StorageNotConfiguredError):
        build_file_storage(_settings(environment="production", **incomplete))


def test_production_without_any_object_store_refuses_to_start() -> None:
    """The whole point: a production process with nowhere durable to put a file
    must fail loudly rather than write to a disk the next deploy destroys."""
    with pytest.raises(StorageNotConfiguredError) as caught:
        build_file_storage(
            _settings(environment="production", azure_storage_connection_string=None)
        )
    # The message has to name the variables — this fires during a deploy, and
    # whoever reads it is not looking at this file.
    message = str(caught.value)
    assert "SPACES_ENDPOINT_URL" in message
    assert "AZURE_STORAGE_CONNECTION_STRING" in message


def test_an_empty_connection_string_counts_as_unset() -> None:
    """An env var set to "" is the shape a broken deploy actually takes."""
    with pytest.raises(StorageNotConfiguredError):
        build_file_storage(
            _settings(
                environment="production",
                azure_storage_connection_string="",
                spaces_endpoint_url="",
                spaces_access_key_id="",
                spaces_secret_access_key="",
            )
        )


class _FakeS3Client:
    """Just enough of the boto3 S3 client to exercise SpacesStorage offline."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.fail_with: str | None = None

    def _maybe_fail(self, operation: str) -> None:
        if self.fail_with:
            from botocore.exceptions import ClientError

            raise ClientError({"Error": {"Code": self.fail_with}}, operation)

    def put_object(self, *, Bucket: str, Key: str, Body: bytes) -> None:  # noqa: N803
        self._maybe_fail("PutObject")
        self.objects[(Bucket, Key)] = Body

    def get_object(self, *, Bucket: str, Key: str) -> dict:  # noqa: N803
        self._maybe_fail("GetObject")
        try:
            body = self.objects[(Bucket, Key)]
        except KeyError:
            from botocore.exceptions import ClientError

            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject") from None
        return {"Body": io.BytesIO(body)}


def _spaces_with_fake_client() -> tuple[SpacesStorage, _FakeS3Client]:
    storage = SpacesStorage(
        endpoint_url="https://fra1.digitaloceanspaces.com",
        region="fra1",
        bucket="okadadrop-uploads",
        access_key_id="DO00EXAMPLE",
        secret_access_key="s3cret",
    )
    fake = _FakeS3Client()
    storage._cached_client = fake  # noqa: SLF001 - no network in tests
    return storage, fake


async def test_spaces_storage_round_trips() -> None:
    storage, _ = _spaces_with_fake_client()
    key = await storage.save(key="riders/abc/licence.jpg", data=b"bytes")
    assert key == "riders/abc/licence.jpg"
    assert await storage.load(key) == b"bytes"


async def test_spaces_storage_reports_a_missing_object_as_not_found() -> None:
    """A deleted or never-written key is a 404, not a 500."""
    from app.core.exceptions import NotFoundError

    storage, _ = _spaces_with_fake_client()
    with pytest.raises(NotFoundError):
        await storage.load("riders/abc/nothing-here.jpg")


async def test_spaces_storage_names_the_bucket_when_it_cannot_write() -> None:
    """A wrong bucket or a bad key is a deployment fault, and has to read like one."""
    storage, fake = _spaces_with_fake_client()
    fake.fail_with = "NoSuchBucket"
    with pytest.raises(StorageNotConfiguredError) as caught:
        await storage.save(key="riders/abc/licence.jpg", data=b"bytes")
    assert "okadadrop-uploads" in str(caught.value)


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
