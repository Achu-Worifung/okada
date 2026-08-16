"""Demand history → the rider heatmap.

Riders used to go online and guess. These cover the aggregate that replaces the
guess: bookings bucketed by place and hour-of-week, weighted toward recent ones
and toward the ones that never found a rider, with a floor that keeps a single
address from painting a hotspot.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.modules.deliveries.models import Delivery
from app.modules.demand import geohash
from app.modules.demand.repository import DemandCellRepository, DemandSampleRepository
from app.modules.demand.service import DemandAggregator, DemandQueryService, level_for
from app.modules.enums import (
    DeliveryStatus,
    PackageSize,
    PaymentMethod,
    UserRole,
)
from app.modules.users.models import User

# Two points in Accra ~9 km apart, which is far more than a precision-6 cell.
MAKOLA = (5.5470, -0.2100)
EAST_LEGON = (5.6350, -0.1550)


async def _seed_deliveries(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    at: tuple[float, float],
    when: datetime,
    count: int,
    status: DeliveryStatus = DeliveryStatus.DELIVERED,
    fare: float = 20.0,
) -> None:
    """``count`` bookings made from one point at one moment."""
    lat, lng = at
    async with sessionmaker() as session:
        sender_id = uuid.uuid4()
        session.add(
            User(
                id=sender_id,
                phone=f"+23320{uuid.uuid4().int % 10_000_000:07d}",
                role=UserRole.SENDER,
            )
        )
        for _ in range(count):
            session.add(
                Delivery(
                    sender_id=sender_id,
                    pickup_address="Pickup",
                    pickup_lat=lat,
                    pickup_lng=lng,
                    dropoff_address="Dropoff",
                    dropoff_lat=lat + 0.02,
                    dropoff_lng=lng + 0.02,
                    package_size=PackageSize.SMALL,
                    recipient_name="Ama",
                    recipient_phone="+233241111111",
                    status=status,
                    base_fare=5.0,
                    distance_km=3.0,
                    distance_fee=10.0,
                    service_fee=5.0,
                    total_fare=fare,
                    payment_method=PaymentMethod.CASH,
                    created_at=when,
                )
            )
        await session.commit()


async def _rebuild(
    sessionmaker: async_sessionmaker[AsyncSession], *, now: datetime
) -> int:
    async with sessionmaker() as session:
        aggregator = DemandAggregator(
            DemandSampleRepository(session),
            DemandCellRepository(session),
            get_settings(),
        )
        count = await aggregator.rebuild(now=now)
        await session.commit()
        return count


async def _cells_at(
    sessionmaker: async_sessionmaker[AsyncSession],
    point: tuple[float, float],
    *,
    now: datetime,
    horizon_h: int = 0,
    radius_km: float = 5.0,
) -> list:
    async with sessionmaker() as session:
        service = DemandQueryService(DemandCellRepository(session))
        cells, _ = await service.heatmap(
            point[0], point[1], radius_km=radius_km, horizon_h=horizon_h, now=now
        )
        return cells


# --- geohash ----------------------------------------------------------------


def test_geohash_encodes_a_known_point() -> None:
    """Against a published value, so a bit-order slip can't pass unnoticed."""
    assert geohash.encode(57.64911, 10.40744, precision=11) == "u4pruydqqvj"


def test_geohash_bounds_contain_the_encoded_point() -> None:
    lat, lng = MAKOLA
    box = geohash.bounds(geohash.encode(lat, lng, 6))
    assert box.south <= lat <= box.north
    assert box.west <= lng <= box.east
    # Precision 6 is roughly 1.2 km x 0.6 km — the grain the heatmap promises.
    assert 0.3 < (box.north - box.south) * 110.574 < 1.0


def test_nearby_points_share_a_cell_and_distant_ones_do_not() -> None:
    lat, lng = MAKOLA
    assert geohash.encode(lat, lng, 6) == geohash.encode(lat + 0.0005, lng, 6)
    assert geohash.encode(*MAKOLA, 6) != geohash.encode(*EAST_LEGON, 6)


def test_geohash_bounds_rejects_a_bad_character() -> None:
    """A corrupted key must fail loudly, not decode to somewhere in the sea."""
    with pytest.raises(ValueError):
        geohash.bounds("ge0ha!")


def test_level_bands() -> None:
    assert level_for(0.9) == "high"
    assert level_for(0.5) == "medium"
    assert level_for(0.1) == "low"


# --- aggregation ------------------------------------------------------------


async def test_rebuild_buckets_by_cell_and_hour(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime(2026, 8, 14, 12, 0, tzinfo=UTC)  # a Friday
    # Same place, two different hours → two slots, not one cell.
    await _seed_deliveries(
        sessionmaker, at=MAKOLA, when=now - timedelta(days=7), count=4
    )
    await _seed_deliveries(
        sessionmaker, at=MAKOLA, when=now - timedelta(days=7, hours=3), count=5
    )
    assert await _rebuild(sessionmaker, now=now) == 2

    cells = await _cells_at(sessionmaker, MAKOLA, now=now)
    assert len(cells) == 1
    assert cells[0].geohash == geohash.encode(*MAKOLA, 6)
    assert cells[0].sample_count == 4
    assert cells[0].day_of_week == 4  # Friday
    assert cells[0].hour == 12


async def test_thin_cells_are_dropped(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Two bookings aren't a pattern — and at this resolution could be one home."""
    now = datetime(2026, 8, 14, 12, 0, tzinfo=UTC)
    await _seed_deliveries(
        sessionmaker, at=MAKOLA, when=now - timedelta(days=7), count=2
    )
    assert await _rebuild(sessionmaker, now=now) == 0
    assert await _cells_at(sessionmaker, MAKOLA, now=now) == []


async def test_unmet_demand_outweighs_a_served_delivery(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A place where nobody was is the signal the whole feature exists for."""
    now = datetime(2026, 8, 14, 12, 0, tzinfo=UTC)
    when = now - timedelta(days=7)
    await _seed_deliveries(sessionmaker, at=MAKOLA, when=when, count=4)
    await _seed_deliveries(
        sessionmaker, at=EAST_LEGON, when=when, count=4, status=DeliveryStatus.EXPIRED
    )
    await _rebuild(sessionmaker, now=now)

    cells = await _cells_at(sessionmaker, MAKOLA, now=now, radius_km=20)
    by_hash = {c.geohash: c for c in cells}
    served = by_hash[geohash.encode(*MAKOLA, 6)]
    unmet = by_hash[geohash.encode(*EAST_LEGON, 6)]
    assert unmet.unmet_count == 4
    assert served.unmet_count == 0
    assert unmet.score > served.score


async def test_recent_demand_outweighs_old_demand(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime(2026, 8, 14, 12, 0, tzinfo=UTC)
    await _seed_deliveries(
        sessionmaker, at=MAKOLA, when=now - timedelta(days=7), count=4
    )
    await _seed_deliveries(
        sessionmaker, at=EAST_LEGON, when=now - timedelta(days=70), count=4
    )
    await _rebuild(sessionmaker, now=now)

    cells = await _cells_at(sessionmaker, MAKOLA, now=now, radius_km=20)
    by_hash = {c.geohash: c for c in cells}
    assert by_hash[geohash.encode(*MAKOLA, 6)].score == 1.0
    assert by_hash[geohash.encode(*EAST_LEGON, 6)].score < 1.0


async def test_cancelled_bookings_are_not_demand(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A booking the sender withdrew was never work a rider could have taken."""
    now = datetime(2026, 8, 14, 12, 0, tzinfo=UTC)
    await _seed_deliveries(
        sessionmaker,
        at=MAKOLA,
        when=now - timedelta(days=7),
        count=6,
        status=DeliveryStatus.CANCELLED,
    )
    assert await _rebuild(sessionmaker, now=now) == 0


async def test_history_outside_the_window_is_ignored(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime(2026, 8, 14, 12, 0, tzinfo=UTC)
    weeks = get_settings().demand_window_weeks
    await _seed_deliveries(
        sessionmaker, at=MAKOLA, when=now - timedelta(weeks=weeks + 2), count=8
    )
    assert await _rebuild(sessionmaker, now=now) == 0


async def test_each_slot_normalises_against_its_own_peak(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Otherwise a quiet Tuesday morning renders blank against Friday's peak,
    and the rider working Tuesday morning is told nothing."""
    now = datetime(2026, 8, 14, 12, 0, tzinfo=UTC)
    busy = now - timedelta(days=7)  # Friday noon
    quiet = now - timedelta(days=9)  # Wednesday noon
    await _seed_deliveries(sessionmaker, at=MAKOLA, when=busy, count=40)
    await _seed_deliveries(sessionmaker, at=EAST_LEGON, when=quiet, count=3)
    await _rebuild(sessionmaker, now=now)

    # Wednesday's cell is the peak of *its* slot, so it still shades fully.
    wednesday = await _cells_at(
        sessionmaker, EAST_LEGON, now=now - timedelta(days=2), radius_km=20
    )
    assert [c.score for c in wednesday] == [1.0]


# --- read path --------------------------------------------------------------


async def test_heatmap_excludes_cells_outside_the_radius(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime(2026, 8, 14, 12, 0, tzinfo=UTC)
    when = now - timedelta(days=7)
    await _seed_deliveries(sessionmaker, at=MAKOLA, when=when, count=4)
    await _seed_deliveries(sessionmaker, at=EAST_LEGON, when=when, count=4)
    await _rebuild(sessionmaker, now=now)

    # ~9 km apart: a 20 km look sees both, a 5 km look sees only the near one.
    assert len(await _cells_at(sessionmaker, MAKOLA, now=now, radius_km=20)) == 2
    near = await _cells_at(sessionmaker, MAKOLA, now=now, radius_km=5)
    assert [c.geohash for c in near] == [geohash.encode(*MAKOLA, 6)]


async def test_horizon_moves_to_a_later_hour(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The point of the feature: where to be *later*, not only where work is now."""
    now = datetime(2026, 8, 14, 12, 0, tzinfo=UTC)
    # Demand exists at 14:00 on Fridays, and none at 12:00.
    await _seed_deliveries(
        sessionmaker, at=MAKOLA, when=now - timedelta(days=7) + timedelta(hours=2), count=4
    )
    await _rebuild(sessionmaker, now=now)

    assert await _cells_at(sessionmaker, MAKOLA, now=now, horizon_h=0) == []
    assert len(await _cells_at(sessionmaker, MAKOLA, now=now, horizon_h=2)) == 1


async def test_heatmap_endpoint_returns_drawable_cells(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime.now(UTC)
    await _seed_deliveries(sessionmaker, at=MAKOLA, when=now - timedelta(days=7), count=5)
    await _rebuild(sessionmaker, now=now)

    response = await client.get(
        "/api/v1/demand/heatmap",
        params={"lat": MAKOLA[0], "lng": MAKOLA[1], "radius_km": 5},
        headers=auth_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["hour"] == now.hour
    assert body["computed_at"] is not None

    cell = body["cells"][0]
    assert cell["level"] in {"low", "medium", "high"}
    assert cell["sample_count"] == 5
    assert cell["avg_fare"] == 20.0
    # The bounds are what the app draws, so they must actually enclose the centre.
    box = cell["bounds"]
    assert box["south"] <= cell["center_lat"] <= box["north"]
    assert box["west"] <= cell["center_lng"] <= box["east"]


async def test_heatmap_is_empty_before_any_history(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """A new region has no data for months — that must read as empty, not error."""
    response = await client.get(
        "/api/v1/demand/heatmap",
        params={"lat": MAKOLA[0], "lng": MAKOLA[1]},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["cells"] == []
    assert response.json()["computed_at"] is None


async def test_heatmap_requires_authentication(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v1/demand/heatmap", params={"lat": MAKOLA[0], "lng": MAKOLA[1]}
    )
    assert response.status_code == 401
