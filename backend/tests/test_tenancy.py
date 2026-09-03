"""Multi-tenancy: the column that decides whether a row is visible at all.

A cross-tenant leak between two competing Ghanaian fleets would end the company,
so tenancy is enforced in two independent places: a column default here in the
application, and PostgreSQL row-level security underneath it. This file covers
the first layer and the structural invariants both layers depend on.

The schema guard below is the most valuable test in the file, and it is written
now rather than later on purpose. It is what stops the next twenty tables from
quietly shipping without a ``tenant_id`` — the gap a leak hides in — and it will
be extended to demand a row-level-security policy per table when those land.
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import app.models  # noqa: F401  (register every model on Base.metadata)
from app.core.database import Base
from app.core.tenancy import (
    DEFAULT_TENANT_ID,
    GLOBAL_TABLES,
    TENANT_TABLES,
    active_tenant_id,
    current_tenant_id,
)
from app.modules.deliveries.models import Delivery
from app.modules.enums import PackageSize, PaymentMethod, PlanTier
from app.modules.tenants.models import Tenant
from app.modules.tenants.repository import PlanRepository, TenantRepository
from app.modules.users.models import User

# -- the schema guard ------------------------------------------------------


def _scoped_table_names() -> set[str]:
    """Tables whose model declares :class:`TenantScoped`.

    Asked of the mixin rather than of a ``tenant_id`` column, because those are
    not the same question. ``impersonation_sessions`` has a ``tenant_id`` and is
    deliberately global: the column records *which fleet was looked at* by our
    own staff, not which fleet owns the row — and a fleet must be able to read
    that record without being able to hide it. Inferring tenancy from a column
    name would have quietly demanded a policy that must not exist.
    """
    from app.core.tenancy import TenantScoped

    return {
        mapper.class_.__tablename__
        for mapper in Base.registry.mappers
        if issubclass(mapper.class_, TenantScoped)
    }


def test_every_table_is_either_tenant_scoped_or_explicitly_global() -> None:
    """No table gets to be neither.

    A table with no ``tenant_id`` cannot carry a row-level-security policy, so
    it is readable by every tenant. That is fine for ``plans`` and deliberate
    for ``tenants``; for anything else it is a hole. Adding a model without
    ``TenantScoped`` should fail here, loudly, rather than in production.
    """
    for name in sorted(Base.metadata.tables):
        scoped = name in _scoped_table_names()
        allowed_global = name in GLOBAL_TABLES
        assert scoped != allowed_global, (
            f"{name!r} is {'both' if scoped and allowed_global else 'neither'} "
            "tenant-scoped and global. Add TenantScoped to the model, or add "
            "the table to GLOBAL_TABLES if it genuinely belongs to no fleet."
        )


def test_tenant_tables_constant_matches_the_models() -> None:
    """The migrations' table list and the models must not drift apart.

    ``TENANT_TABLES`` is a hand-written historical snapshot the tenancy
    migrations iterate over. If a model gains ``tenant_id`` but the constant
    does not, the new table gets a column and no constraint or policy — which
    reads as protected and is not.
    """
    from_models = _scoped_table_names()
    assert from_models == set(TENANT_TABLES), (
        "TENANT_TABLES is out of step with the models. Missing from the "
        f"constant: {sorted(from_models - set(TENANT_TABLES))}. Stale entries: "
        f"{sorted(set(TENANT_TABLES) - from_models)}."
    )


def test_tenant_id_is_not_nullable_anywhere() -> None:
    for name in TENANT_TABLES:
        column = Base.metadata.tables[name].c.tenant_id
        assert not column.nullable, f"{name}.tenant_id must be NOT NULL"


def test_tenant_deletion_is_restricted_not_cascaded() -> None:
    """Deleting a tenant must never silently delete a fleet's history.

    Removing a churned fleet's data is an ordered, audited operation we owe them
    contractually. A ``CASCADE`` here would make it a side effect of one stray
    statement instead.
    """
    for name in TENANT_TABLES:
        fks = [
            fk
            for fk in Base.metadata.tables[name].c.tenant_id.foreign_keys
            if fk.column.table.name == "tenants"
        ]
        assert fks, f"{name}.tenant_id has no foreign key to tenants"
        for fk in fks:
            assert fk.ondelete == "RESTRICT", (
                f"{name}.tenant_id must be ON DELETE RESTRICT, not {fk.ondelete}"
            )


def test_users_are_unique_per_tenant_not_globally() -> None:
    """A rider may ride for two fleets.

    Global phone uniqueness would mean the second fleet to onboard a shared
    rider hits a constraint violation naming a row it is not allowed to see.
    """
    users = Base.metadata.tables["users"]
    unique_sets = [
        tuple(sorted(c.name for c in constraint.columns))
        for constraint in users.constraints
        if constraint.__class__.__name__ == "UniqueConstraint"
    ]
    assert ("phone", "tenant_id") in unique_sets
    assert ("phone",) not in unique_sets
    # The bare index stays, non-unique: OTP login looks a user up by phone
    # before it knows which tenant they belong to.
    assert not users.c.phone.unique


# -- the context variable --------------------------------------------------


def test_absent_context_resolves_to_the_founding_tenant() -> None:
    assert current_tenant_id.get() is None
    assert active_tenant_id() == DEFAULT_TENANT_ID


def test_context_overrides_the_default() -> None:
    other = uuid.uuid4()
    token = current_tenant_id.set(other)
    try:
        assert active_tenant_id() == other
    finally:
        current_tenant_id.reset(token)
        assert active_tenant_id() == DEFAULT_TENANT_ID


# -- stamping --------------------------------------------------------------


async def test_insert_with_no_context_belongs_to_the_founding_tenant(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The property the whole slice rests on.

    No repository, service or route passes a tenant. If this stops working,
    rows start landing on whichever tenant happens to be first in the table.
    """
    async with sessionmaker() as session:
        user = User(phone="+233240000111", name="Ama")
        session.add(user)
        await session.commit()
        assert user.tenant_id == DEFAULT_TENANT_ID


async def test_insert_follows_the_active_tenant(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        rival = Tenant(name="Rival Fleet", slug="rival")
        session.add(rival)
        await session.commit()
        rival_id = rival.id

    token = current_tenant_id.set(rival_id)
    try:
        async with sessionmaker() as session:
            user = User(phone="+233240000222", name="Kofi")
            session.add(user)
            await session.commit()
            assert user.tenant_id == rival_id
    finally:
        current_tenant_id.reset(token)


async def test_the_same_phone_can_exist_in_two_fleets(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        rival = Tenant(name="Rival Fleet", slug="rival")
        session.add(rival)
        await session.commit()
        rival_id = rival.id

    shared = "+233240000333"
    async with sessionmaker() as session:
        session.add(User(phone=shared, name="Kofi"))
        await session.commit()

    token = current_tenant_id.set(rival_id)
    try:
        async with sessionmaker() as session:
            session.add(User(phone=shared, name="Kofi"))
            await session.commit()
    finally:
        current_tenant_id.reset(token)


async def test_a_delivery_is_stamped_like_everything_else(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        sender = User(phone="+233240000444", name="Ama")
        session.add(sender)
        await session.flush()
        delivery = Delivery(
            sender_id=sender.id,
            pickup_address="Osu",
            pickup_lat=5.556,
            pickup_lng=-0.182,
            dropoff_address="East Legon",
            dropoff_lat=5.636,
            dropoff_lng=-0.153,
            package_size=PackageSize.SMALL,
            recipient_name="Ama Mensah",
            recipient_phone="+233209876543",
            base_fare=10.0,
            distance_km=6.2,
            distance_fee=12.0,
            service_fee=2.0,
            total_fare=24.5,
            payment_method=PaymentMethod.CASH,
        )
        session.add(delivery)
        await session.commit()
        assert delivery.tenant_id == DEFAULT_TENANT_ID


# -- the seeded rows -------------------------------------------------------


async def test_the_founding_tenant_is_seeded(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        tenant = await TenantRepository(session).get_by_slug("okadadrop")
        assert tenant is not None
        assert tenant.id == DEFAULT_TENANT_ID
        # Trial, not active: this deployment has never been invoiced, and
        # saying otherwise is the first of many small lies about billing state.
        assert tenant.status.value == "trial"


async def test_the_four_tiers_are_seeded_and_ordered(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        plans = await PlanRepository(session).list_public()
    assert [p.tier for p in plans] == [
        PlanTier.STARTER,
        PlanTier.GROWTH,
        PlanTier.PRO,
        PlanTier.PRO_MAX,
    ]
    assert all(p.currency == "GHS" for p in plans), "prices are cedis, not dollars"


@pytest.mark.parametrize(
    "feature",
    ["feature_masked_calls", "feature_whatsapp", "feature_premium_geocoding"],
)
async def test_the_costly_features_are_off_on_the_cheap_tiers(
    sessionmaker: async_sessionmaker[AsyncSession], feature: str
) -> None:
    """Everything that spends real money per use sits behind the price.

    Masked-call minutes, WhatsApp templates and Google geocodes are billed to us
    per use. A Starter tenant able to reach them is a tenant able to spend our
    margin, which is the shape of the finding that made the original pricing
    lose money on every dispatch.
    """
    async with sessionmaker() as session:
        plans = {p.tier: p for p in await PlanRepository(session).list_public()}
    assert getattr(plans[PlanTier.STARTER], feature) is False
    assert getattr(plans[PlanTier.GROWTH], feature) is False
    assert getattr(plans[PlanTier.PRO], feature) is True


async def test_a_plan_can_be_resolved_from_a_tenant(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        plans = PlanRepository(session)
        growth = next(p for p in await plans.list_public() if p.tier is PlanTier.GROWTH)
        tenant = await TenantRepository(session).get_by_slug("okadadrop")
        assert tenant is not None
        tenant.plan_id = growth.id
        await session.commit()

        resolved = await plans.get_for_tenant(tenant)
        assert resolved is not None and resolved.tier is PlanTier.GROWTH


async def test_a_tenant_with_no_plan_resolves_to_none(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        tenant = Tenant(name="Unpriced", slug="unpriced")
        session.add(tenant)
        await session.flush()
        assert await PlanRepository(session).get_for_tenant(tenant) is None


async def test_a_suspended_tenant_cannot_book_new_work(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Suspension blocks new bookings only.

    Deliveries already in flight always complete, whatever the billing state —
    a fleet whose customers' parcels are stranded over an invoice dispute will
    never renew.
    """
    from app.modules.enums import TenantStatus

    tenant = Tenant(name="Late Payer", slug="late", status=TenantStatus.PAST_DUE)
    assert tenant.is_dispatch_allowed is True
    tenant.status = TenantStatus.SUSPENDED
    assert tenant.is_dispatch_allowed is False


def test_plan_prices_are_whole_minor_units() -> None:
    """Money is integers. A float price is a rounding error waiting to be
    argued about on an invoice."""
    from app.modules.tenants.seed import seed_plans

    for plan in seed_plans():
        assert isinstance(plan["price_minor"], int)
        assert isinstance(plan["overage_per_dispatch_minor"], int)
