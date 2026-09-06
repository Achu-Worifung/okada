"""Shared pytest fixtures.

Tests run against an in-memory SQLite database (StaticPool so the single
connection persists across requests) and the default *fake* providers, so the
whole suite runs with no PostgreSQL, network or external API keys.
"""
from __future__ import annotations

import os
import re
import tempfile
import uuid
from collections.abc import AsyncIterator, Iterator

# Force the dev fakes regardless of the local .env (real env vars take
# precedence over the dotenv file) so the suite always runs offline and the
# tests see the documented defaults, whatever the developer's .env says.
os.environ["PROVIDERS_LIVE"] = "false"
os.environ["REQUIRE_RIDER_VERIFICATION"] = "true"
os.environ["FCM_CREDENTIALS_FILE"] = ""
os.environ["PAYSTACK_SECRET_KEY"] = ""
os.environ["OTP_REQUEST_LIMIT"] = "5"
os.environ["OTP_VERIFY_LIMIT"] = "10"
# Developer-portal password hashing is deliberately expensive in production
# (600k PBKDF2 rounds ≈ 0.3s each). The suite exercises signup and login often
# enough for that to dominate its runtime, and the cost proves nothing here —
# each hash records its own round count, so verification is unaffected.
os.environ["DEVELOPER_PASSWORD_ITERATIONS"] = "1000"
# Platform-collected payments are OFF in production and off by default (see
# Settings.feature_platform_payments) — we do not touch a delivery fare. They
# are switched on for the suite on purpose: the module is parked behind a flag
# rather than deleted, and parked code that nothing exercises does not come back
# cleanly if it is ever needed. ``test_payments_feature_flag.py`` covers the
# default-off case by building its own app.
os.environ["FEATURE_PLATFORM_PAYMENTS"] = "true"
# Isolate uploaded files (rider verification docs) to a throwaway temp dir so
# the suite never writes into the working tree.
# Credential encryption is on for the suite, so the encrypt/decrypt/mask path
# is the one under test rather than a skipped branch. A fixed key: these are
# throwaway ciphertexts in an in-memory database.
os.environ["CREDENTIALS_KEY"] = "test-credentials-key"

os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="soma-uploads-")

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: F401, E402  (register models on Base.metadata)
from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, get_session, get_session_factory  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.enums import UserRole  # noqa: E402
from app.modules.riders.deps import get_redis_client  # noqa: E402
from app.modules.tenants.models import Plan, Tenant  # noqa: E402
from app.modules.tenants.seed import (  # noqa: E402
    seed_default_tenant,
    seed_plans,
)
from app.modules.users.models import User  # noqa: E402
from app.providers.email.base import EmailMessage  # noqa: E402

TEST_PHONE = "+233241234567"
DEV_CODE = "000000"

# The confirmation link the fake email sender records, e.g.
# https://okadadrop.com/verify-email/?token=…&audience=seller
_VERIFY_TOKEN = re.compile(r"[?&]token=([A-Za-z0-9_-]+)")


@pytest.fixture(autouse=True)
def _empty_outbox() -> Iterator[None]:
    """Keep the fake sender's outbox per-test.

    It is a module-level list, so without this a test reading "the last email"
    can pick up one the previous test sent.
    """
    from app.providers.email.fake import clear_outbox

    clear_outbox()
    yield
    clear_outbox()


def last_email() -> EmailMessage:
    """The most recent message the fake sender took. Fails loudly on an empty
    outbox — "no email was sent" is a different bug from "the wrong one was"."""
    from app.providers.email.fake import OUTBOX

    assert OUTBOX, "expected an email to have been sent, but the outbox is empty"
    return OUTBOX[-1]


def verification_token() -> str:
    """Pull the confirmation token out of the last email, the way a recipient
    pulls it out of their inbox — this is the only way in, for tests as for
    anyone else."""
    message = last_email()
    match = _VERIFY_TOKEN.search(message.text)
    assert match, f"no verification link in the last email:\n{message.text}"
    return match.group(1)


@pytest_asyncio.fixture
async def fake_redis() -> AsyncIterator[object]:
    """A shared in-memory Redis (GEO, keys, pub/sub) for the dispatch pipeline."""
    from fakeredis import aioredis

    server = aioredis.FakeServer()
    redis = aioredis.FakeRedis(server=server, decode_responses=True)
    try:
        yield redis
    finally:
        await redis.aclose()


@pytest_asyncio.fixture(autouse=True)
async def _isolate_core_redis(fake_redis: object) -> AsyncIterator[None]:
    """Pin the process-wide Redis singleton to this test's fake.

    Modules that call ``get_redis()`` directly (e.g. the broadcaster) would
    otherwise lazily connect to a real local Redis and cache a client bound to
    the first test's event loop — every later test then dies with
    "Event loop is closed".
    """
    import app.core.redis as core_redis

    core_redis._client = fake_redis  # type: ignore[assignment]
    try:
        yield
    finally:
        core_redis._client = None


@pytest_asyncio.fixture
async def sessionmaker() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    # The schema is built straight from the metadata here, so no migration ever
    # runs and the rows ``0039`` seeds do not exist. Every operational table has
    # a foreign key to ``tenants``, so without this the first insert of any test
    # points at a tenant that is not there.
    async with maker() as session:
        session.add(Tenant(**seed_default_tenant()))
        for plan in seed_plans():
            session.add(Plan(**plan))
        await session.commit()
    try:
        yield maker
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def client(
    sessionmaker: async_sessionmaker[AsyncSession],
    fake_redis: object,
) -> AsyncIterator[AsyncClient]:
    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_session] = override_get_session
    app.dependency_overrides[get_session_factory] = lambda: sessionmaker
    app.dependency_overrides[get_redis_client] = lambda: fake_redis

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient) -> dict[str, str]:
    await client.post("/api/v1/auth/otp/request", json={"phone": TEST_PHONE})
    response = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": TEST_PHONE, "code": DEV_CODE}
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# -- a second fleet, for proving they cannot see each other -----------------

#: A rival fleet. Fixed id so a test can name it without a lookup.
RIVAL_TENANT_ID = uuid.UUID("00000000-0000-0000-0000-0000000000ff")
RIVAL_TENANT_SLUG = "rival"
RIVAL_PHONE = "+233209999001"


@pytest_asyncio.fixture
async def rival_tenant(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> uuid.UUID:
    """A second tenant in the same database.

    Isolation is not something you can test with one fleet: every query looks
    correct when there is nothing else to leak.
    """
    async with sessionmaker() as session:
        session.add(
            Tenant(
                id=RIVAL_TENANT_ID, name="Rival Fleet", slug=RIVAL_TENANT_SLUG
            )
        )
        await session.commit()
    return RIVAL_TENANT_ID


@pytest_asyncio.fixture
async def rival_headers(
    client: AsyncClient,
    sessionmaker: async_sessionmaker[AsyncSession],
    rival_tenant: uuid.UUID,
) -> dict[str, str]:
    """A signed-in user belonging to the rival fleet.

    Built by minting a token directly rather than by walking the OTP flow: login
    resolves a phone to a tenant, and teaching it to pick a fleet is Slice 4's
    job. What this slice needs is a legitimate session on tenant B, which is
    exactly what a signed token with a ``tid`` claim is.
    """
    from app.core.security import create_access_token
    from app.core.tenancy import current_tenant_id

    token_ctx = current_tenant_id.set(rival_tenant)
    try:
        async with sessionmaker() as session:
            user = User(phone=RIVAL_PHONE, name="Rival Rider", role=UserRole.SENDER)
            session.add(user)
            await session.commit()
            user_id, tenant_id = user.id, user.tenant_id
    finally:
        current_tenant_id.reset(token_ctx)

    token = create_access_token(
        subject=str(user_id), settings=get_settings(), tenant_id=tenant_id
    )
    return {"Authorization": f"Bearer {token}"}
