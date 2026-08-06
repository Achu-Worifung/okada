"""The dormant-rider sweep — waitlist riders who stopped coming online.

A region only takes so many riders, and every assigned rider counts against that
cap whether or not they turn up. So a rider who has gone quiet for a long time is
holding a spot an active rider can't have. The nightly sweep moves those riders
to the waitlist: it frees their region spot and blocks them from going online
until they re-join a region — but never bans them (clean record; a returning
rider takes the next open spot).

These drive :class:`InactiveRiderService` directly against a fake DB (like the
presence-reaper tests), and check the spot really opens up, the go-online gate,
and the re-join path — plus that the "last seen online" clock the sweep reads is
stamped where it should be.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError
from app.modules.enums import UserRole
from app.modules.regions.models import Region
from app.modules.regions.repository import RegionRepository
from app.modules.regions.service import RegionService
from app.modules.riders.lifecycle import InactiveRiderService
from app.modules.riders.models import Rider, RiderModerationEvent
from app.modules.riders.repository import RiderRepository
from app.modules.riders.schemas import RiderOnlineUpdate
from app.modules.riders.service import RiderService
from app.modules.users.models import User


async def _seed_rider(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    last_online_days_ago: int | None,
    joined_days_ago: int = 1,
    is_online: bool = False,
    is_banned: bool = False,
    waitlisted: bool = False,
    region_id: uuid.UUID | None = None,
    waitlisted_region_id: uuid.UUID | None = None,
    role: UserRole = UserRole.RIDER,
) -> uuid.UUID:
    """A rider user + rider row with a chosen last-online / sign-up age."""
    user_id = uuid.uuid4()
    now = datetime.now(UTC)
    last_online = (
        None if last_online_days_ago is None
        else now - timedelta(days=last_online_days_ago)
    )
    async with sessionmaker() as session:
        session.add(
            User(
                id=user_id,
                phone=f"+23320{uuid.uuid4().int % 10_000_000:07d}",
                role=role,
                is_banned=is_banned,
                created_at=now - timedelta(days=joined_days_ago),
            )
        )
        session.add(
            Rider(
                user_id=user_id,
                is_online=is_online,
                waitlisted=waitlisted,
                region_id=region_id,
                waitlisted_region_id=waitlisted_region_id,
                last_online_at=last_online,
                created_at=now - timedelta(days=joined_days_ago),
            )
        )
        await session.commit()
    return user_id


async def _seed_region(
    sessionmaker: async_sessionmaker[AsyncSession], *, cap: int = 1
) -> uuid.UUID:
    region_id = uuid.uuid4()
    async with sessionmaker() as session:
        session.add(
            Region(id=region_id, name="Accra", slug=f"accra-{region_id.hex[:6]}", rider_cap=cap)
        )
        await session.commit()
    return region_id


def _service(session: AsyncSession, settings) -> InactiveRiderService:
    return InactiveRiderService(RiderRepository(session), settings)


async def _run_sweep(
    sessionmaker: async_sessionmaker[AsyncSession], settings
) -> int:
    async with sessionmaker() as session:
        count = await _service(session, settings).waitlist_inactive()
        await session.commit()
        return count


async def _reload(
    sessionmaker: async_sessionmaker[AsyncSession], user_id: uuid.UUID
) -> tuple[User, Rider]:
    async with sessionmaker() as session:
        user = await session.get(User, user_id)
        rider = await RiderRepository(session).get_by_user(user_id)
        assert user is not None and rider is not None
        return user, rider


async def _moderation_events(
    sessionmaker: async_sessionmaker[AsyncSession], user_id: uuid.UUID
) -> list[RiderModerationEvent]:
    async with sessionmaker() as session:
        result = await session.execute(
            select(RiderModerationEvent).where(
                RiderModerationEvent.user_id == user_id
            )
        )
        return list(result.scalars().all())


async def _rider_count(
    sessionmaker: async_sessionmaker[AsyncSession], region_id: uuid.UUID
) -> int:
    async with sessionmaker() as session:
        return await RegionRepository(session).rider_count(region_id)


async def test_dormant_rider_is_waitlisted_not_banned(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A rider who last came online long ago is moved to the waitlist and knocked
    offline, with a ``waitlist`` moderation entry — and is *not* banned."""
    settings = get_settings()  # inactive_rider_max_days = 30
    region_id = await _seed_region(sessionmaker, cap=1)
    user_id = await _seed_rider(
        sessionmaker, last_online_days_ago=40, region_id=region_id
    )

    assert await _run_sweep(sessionmaker, settings) == 1

    user, rider = await _reload(sessionmaker, user_id)
    assert rider.waitlisted is True
    assert rider.waitlisted_at is not None
    assert rider.region_id is None  # spot vacated
    assert rider.waitlisted_region_id == region_id  # ...but remembered
    assert rider.is_online is False
    assert user.is_banned is False  # waitlisted, never banned

    events = await _moderation_events(sessionmaker, user_id)
    assert len(events) == 1
    assert events[0].action == "waitlist"
    assert events[0].actor == "system"


async def test_waitlisting_frees_the_region_spot(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The whole point: a dormant rider's spot opens up so a new rider can take
    it. A cap-1 region full of one dormant rider accepts a newcomer after the
    sweep."""
    settings = get_settings()
    region_id = await _seed_region(sessionmaker, cap=1)
    await _seed_rider(sessionmaker, last_online_days_ago=45, region_id=region_id)
    assert await _rider_count(sessionmaker, region_id) == 1  # full

    assert await _run_sweep(sessionmaker, settings) == 1
    assert await _rider_count(sessionmaker, region_id) == 0  # spot freed

    # A brand-new rider can now join the region that was full a moment ago.
    newcomer = uuid.uuid4()
    async with sessionmaker() as session:
        session.add(User(id=newcomer, phone="+233240000001", role=UserRole.RIDER))
        await session.commit()
    async with sessionmaker() as session:
        service = RegionService(
            RegionRepository(session), RiderRepository(session), settings
        )
        rider = await service.assign_rider(newcomer, region_id)
        await session.commit()
        assert rider.region_id == region_id


async def test_recently_online_rider_is_spared(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings()
    user_id = await _seed_rider(sessionmaker, last_online_days_ago=5)

    assert await _run_sweep(sessionmaker, settings) == 0

    _user, rider = await _reload(sessionmaker, user_id)
    assert rider.waitlisted is False
    assert await _moderation_events(sessionmaker, user_id) == []


async def test_currently_online_rider_is_never_dormant(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A rider on a long unbroken online stretch has a stale ``last_online_at`` but
    is still online — the sweep must not mistake them for dormant."""
    settings = get_settings()
    user_id = await _seed_rider(
        sessionmaker, last_online_days_ago=90, is_online=True
    )

    assert await _run_sweep(sessionmaker, settings) == 0
    _user, rider = await _reload(sessionmaker, user_id)
    assert rider.waitlisted is False


async def test_already_waitlisted_rider_is_left_alone(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """An already-waitlisted dormant rider isn't re-processed — no duplicate log."""
    settings = get_settings()
    user_id = await _seed_rider(
        sessionmaker, last_online_days_ago=99, waitlisted=True
    )

    assert await _run_sweep(sessionmaker, settings) == 0
    assert await _moderation_events(sessionmaker, user_id) == []


async def test_banned_rider_is_left_alone(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A banned rider is already out of the pool — the sweep doesn't touch them."""
    settings = get_settings()
    user_id = await _seed_rider(
        sessionmaker, last_online_days_ago=99, is_banned=True
    )

    assert await _run_sweep(sessionmaker, settings) == 0
    _user, rider = await _reload(sessionmaker, user_id)
    assert rider.waitlisted is False


async def test_never_online_rider_counts_from_signup(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A rider who never came online is measured from sign-up: an old account goes
    to the waitlist, a freshly-signed-up one stays."""
    settings = get_settings()
    old = await _seed_rider(
        sessionmaker, last_online_days_ago=None, joined_days_ago=45
    )
    fresh = await _seed_rider(
        sessionmaker, last_online_days_ago=None, joined_days_ago=2
    )

    assert await _run_sweep(sessionmaker, settings) == 1

    assert (await _reload(sessionmaker, old))[1].waitlisted is True
    assert (await _reload(sessionmaker, fresh))[1].waitlisted is False


async def test_zero_window_disables_the_sweep(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings().model_copy(update={"inactive_rider_max_days": 0})
    user_id = await _seed_rider(sessionmaker, last_online_days_ago=365)

    assert await _run_sweep(sessionmaker, settings) == 0
    assert (await _reload(sessionmaker, user_id))[1].waitlisted is False


async def test_sweep_is_idempotent(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings()
    await _seed_rider(sessionmaker, last_online_days_ago=60)

    assert await _run_sweep(sessionmaker, settings) == 1
    # Second pass finds the (now waitlisted) rider already handled.
    assert await _run_sweep(sessionmaker, settings) == 0


async def test_notifies_waitlisted_rider(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The sweep sends the rider a heads-up so a returning rider knows their spot
    was released — best-effort, after the waitlisting is flushed."""
    settings = get_settings()
    user_id = await _seed_rider(sessionmaker, last_online_days_ago=40)

    sent: list[tuple[uuid.UUID, str]] = []

    class RecordingNotifier:
        async def notify_offer(self, *a, **k):  # pragma: no cover - unused
            return None

        async def notify_status(self, *a, **k):  # pragma: no cover - unused
            return None

        async def notify_milestone(self, uid, *, title, body):
            sent.append((uid, title))

        async def notify_document_expiring(self, *a, **k):  # pragma: no cover
            return None

    async with sessionmaker() as session:
        service = InactiveRiderService(
            RiderRepository(session), settings, RecordingNotifier()
        )
        await service.waitlist_inactive()
        await session.commit()

    assert sent == [(user_id, "You've been moved to the waitlist")]


# ----- the go-online gate + the way back -------------------------------------


async def test_waitlisted_rider_cannot_go_online(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A waitlisted rider is blocked from coming online until they re-join a
    region — but can still go offline."""
    user_id = await _seed_rider(
        sessionmaker, last_online_days_ago=None, waitlisted=True
    )

    async with sessionmaker() as session:
        service = RiderService(RiderRepository(session))
        with pytest.raises(ForbiddenError) as excinfo:
            await service.set_online(
                user_id,
                RiderOnlineUpdate(is_online=True, current_lat=5.5, current_lng=-0.2),
            )
    assert excinfo.value.details.get("reason") == "waitlisted"

    # Going offline is always allowed, even on the waitlist.
    async with sessionmaker() as session:
        service = RiderService(RiderRepository(session))
        rider = await service.set_online(user_id, RiderOnlineUpdate(is_online=False))
        await session.commit()
        assert rider.is_online is False


async def test_rejoining_a_different_region_clears_the_waitlist(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Picking any region with room takes the rider off the waitlist (and forgets
    the remembered one), and they can go online again."""
    settings = get_settings()
    old_region = await _seed_region(sessionmaker, cap=5)
    new_region = await _seed_region(sessionmaker, cap=5)
    user_id = await _seed_rider(
        sessionmaker,
        last_online_days_ago=None,
        waitlisted=True,
        waitlisted_region_id=old_region,
    )

    async with sessionmaker() as session:
        service = RegionService(
            RegionRepository(session), RiderRepository(session), settings
        )
        rider = await service.assign_rider(user_id, new_region)
        await session.commit()
        assert rider.waitlisted is False
        assert rider.waitlisted_at is None
        assert rider.waitlisted_region_id is None
        assert rider.region_id == new_region

    # No longer gated — they can come online.
    async with sessionmaker() as session:
        service = RiderService(RiderRepository(session))
        rider = await service.set_online(
            user_id,
            RiderOnlineUpdate(is_online=True, current_lat=5.5, current_lng=-0.2),
        )
        await session.commit()
        assert rider.is_online is True


# ----- remember + auto-restore the old spot ----------------------------------


async def _restore(
    sessionmaker: async_sessionmaker[AsyncSession], settings, user_id: uuid.UUID
):
    async with sessionmaker() as session:
        service = RegionService(
            RegionRepository(session), RiderRepository(session), settings
        )
        rider = await service.restore_from_waitlist(user_id)
        await session.commit()
        return rider


async def test_restore_gives_back_the_old_spot_when_free(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A returning rider is handed their remembered region back when it has room —
    no need to re-pick."""
    settings = get_settings()
    region_id = await _seed_region(sessionmaker, cap=5)
    user_id = await _seed_rider(
        sessionmaker,
        last_online_days_ago=None,
        waitlisted=True,
        waitlisted_region_id=region_id,
    )

    rider = await _restore(sessionmaker, settings, user_id)
    assert rider is not None
    assert rider.region_id == region_id
    assert rider.waitlisted is False
    assert rider.waitlisted_region_id is None


async def test_restore_blocked_when_old_region_filled_up(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """If the remembered region filled up while they were away, restore refuses so
    the rider is steered to pick another — and they stay waitlisted meanwhile."""
    settings = get_settings()
    region_id = await _seed_region(sessionmaker, cap=1)
    # An active rider took the one spot in the meantime.
    await _seed_rider(sessionmaker, last_online_days_ago=1, region_id=region_id)
    user_id = await _seed_rider(
        sessionmaker,
        last_online_days_ago=None,
        waitlisted=True,
        waitlisted_region_id=region_id,
    )

    with pytest.raises(ConflictError) as excinfo:
        await _restore(sessionmaker, settings, user_id)
    assert excinfo.value.details.get("reason") == "region_full"

    _user, rider = await _reload(sessionmaker, user_id)
    assert rider.waitlisted is True  # still on the waitlist
    assert rider.region_id is None


async def test_restore_is_a_noop_for_a_rider_not_waitlisted(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings()
    region_id = await _seed_region(sessionmaker, cap=5)
    user_id = await _seed_rider(
        sessionmaker, last_online_days_ago=1, region_id=region_id
    )

    rider = await _restore(sessionmaker, settings, user_id)
    assert rider is not None
    assert rider.region_id == region_id
    assert rider.waitlisted is False


# ----- the "last seen online" clock the sweep reads -------------------------


async def test_going_online_then_offline_stamps_last_online(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """set_online refreshes ``last_online_at`` when a rider comes online and when
    an online session ends — the two moments the dormancy clock resets."""
    user_id = uuid.uuid4()
    async with sessionmaker() as session:
        session.add(User(id=user_id, phone="+233241111111", role=UserRole.RIDER))
        await session.commit()

    async with sessionmaker() as session:
        service = RiderService(RiderRepository(session))
        rider = await service.set_online(
            user_id, RiderOnlineUpdate(is_online=True, current_lat=5.5, current_lng=-0.2)
        )
        await session.commit()
        online_at = rider.last_online_at
    assert online_at is not None

    async with sessionmaker() as session:
        service = RiderService(RiderRepository(session))
        rider = await service.set_online(user_id, RiderOnlineUpdate(is_online=False))
        await session.commit()
        offline_at = rider.last_online_at
    assert offline_at is not None and offline_at >= online_at


async def test_redundant_offline_ping_does_not_refresh_clock(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A rider who is already offline pinging offline again mustn't look active —
    the dormancy clock stays put."""
    user_id = uuid.uuid4()
    stale = datetime.now(UTC) - timedelta(days=50)
    async with sessionmaker() as session:
        session.add(User(id=user_id, phone="+233242222222", role=UserRole.RIDER))
        session.add(Rider(user_id=user_id, is_online=False, last_online_at=stale))
        await session.commit()

    async with sessionmaker() as session:
        service = RiderService(RiderRepository(session))
        rider = await service.set_online(user_id, RiderOnlineUpdate(is_online=False))
        await session.commit()
        # SQLite round-trips a naive datetime; the instant is what matters.
        assert rider.last_online_at.replace(tzinfo=UTC) == stale
