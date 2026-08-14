"""Opening hours: the schedule that opens and closes a store by itself.

Two halves worth holding apart — the arithmetic in
:mod:`app.modules.stores.hours` (unit-testable without a database) and the
promise that the SQL browse filter agrees with the model property, which is the
bug that would let a store show up in browse while its own screen calls it
closed.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

from app.modules.stores.hours import (
    Window,
    covers,
    format_hhmm,
    next_close_at,
    next_open_at,
    normalize,
    parse_hhmm,
)
from tests.test_sellers import add_item, open_store, register_seller

# Monday 2026-08-10 through Sunday 2026-08-16 — the week the fixtures live in.
MONDAY = datetime(2026, 8, 10, tzinfo=UTC)


def at(weekday: int, hour: int, minute: int = 0) -> datetime:
    """A moment in the fixture week: ``at(4, 19)`` is Friday 19:00."""
    return MONDAY + timedelta(days=weekday, hours=hour, minutes=minute)


def hours(weekday: int, opens: str, closes: str) -> dict:
    return {"weekday": weekday, "opens_at": opens, "closes_at": closes}


def sent(moment: datetime) -> str:
    """A moment the way the API writes it — UTC, with a ``Z``."""
    return moment.isoformat().replace("+00:00", "Z")


# --- the arithmetic --------------------------------------------------------


def test_hhmm_round_trips() -> None:
    assert parse_hhmm("08:30") == 510
    assert parse_hhmm("24:00") == 1440
    assert format_hhmm(510) == "08:30"
    with pytest.raises(ValueError):
        parse_hhmm("8:30")
    with pytest.raises(ValueError):
        parse_hhmm("25:00")


def test_overlapping_windows_are_merged() -> None:
    tidy = normalize([Window(0, 480, 720), Window(0, 660, 900)])
    assert tidy == [Window(0, 480, 900)]


def test_separate_services_stay_separate() -> None:
    """Lunch and dinner are two windows, and the gap between them is shut."""
    tidy = normalize([Window(0, 660, 900), Window(0, 1020, 1320)])
    assert tidy == [Window(0, 660, 900), Window(0, 1020, 1320)]
    assert covers(tidy, at(0, 12)) is True
    assert covers(tidy, at(0, 16)) is False
    assert covers(tidy, at(0, 18)) is True


def test_a_night_that_runs_past_midnight_is_split() -> None:
    """Friday 18:00–02:00 is Friday evening and the small hours of Saturday."""
    tidy = normalize([Window(4, 1080, 120)])
    assert tidy == [Window(4, 1080, 1440), Window(5, 0, 120)]
    assert covers(tidy, at(4, 23)) is True
    assert covers(tidy, at(5, 1)) is True
    assert covers(tidy, at(5, 3)) is False


def test_a_sunday_night_wraps_onto_monday() -> None:
    tidy = normalize([Window(6, 1320, 60)])
    assert tidy == [Window(0, 0, 60), Window(6, 1320, 1440)]


def test_next_open_walks_forward_and_wraps_the_week() -> None:
    tidy = normalize([Window(0, 480, 1020)])  # Mondays only, 08:00–17:00
    assert next_open_at(tidy, at(0, 6)) == at(0, 8)
    # Already past Monday's service: the next one is next Monday.
    assert next_open_at(tidy, at(2, 9)) == at(7, 8)


def test_closing_time_follows_a_window_through_midnight() -> None:
    tidy = normalize([Window(4, 1200, 120)])  # Friday 20:00 – Saturday 02:00
    assert next_close_at(tidy, at(4, 23)) == at(5, 2)
    assert next_close_at(tidy, at(5, 3)) is None  # shut: nothing to close


def test_open_all_week_never_closes() -> None:
    tidy = normalize([Window(day, 0, 1440) for day in range(7)])
    assert covers(tidy, at(3, 4)) is True
    assert next_close_at(tidy, at(3, 4)) is None


# --- the seller API --------------------------------------------------------


async def set_hours(client: AsyncClient, headers: dict, windows: list[dict]) -> dict:
    response = await client.put(
        "/api/v1/seller/store",
        json={"hours": windows, "hours_enabled": True},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


async def test_a_store_without_hours_is_unchanged(client: AsyncClient) -> None:
    """The switch alone still decides, exactly as before hours existed."""
    headers = await register_seller(client)
    store = await open_store(client, headers)
    assert store["hours_enabled"] is False
    assert store["hours"] == []
    assert store["is_open"] is True
    assert store["is_open_now"] is True
    assert store["closes_next"] is None


async def test_hours_are_normalized_on_save(client: AsyncClient) -> None:
    headers = await register_seller(client)
    await open_store(client, headers)
    store = await set_hours(
        client,
        headers,
        [
            hours(0, "08:00", "12:00"),
            hours(0, "11:00", "15:00"),  # overlaps the first — one window
            hours(4, "18:00", "02:00"),  # runs past midnight — two windows
        ],
    )
    assert store["hours"] == [
        {"weekday": 0, "opens_at": "08:00", "closes_at": "15:00"},
        {"weekday": 4, "opens_at": "18:00", "closes_at": "24:00"},
        {"weekday": 5, "opens_at": "00:00", "closes_at": "02:00"},
    ]
    assert store["hours_enabled"] is True


async def test_a_schedule_cannot_be_switched_on_empty(client: AsyncClient) -> None:
    """Otherwise the seller silently vanishes from the shop."""
    headers = await register_seller(client)
    await open_store(client, headers)
    refused = await client.put(
        "/api/v1/seller/store", json={"hours_enabled": True}, headers=headers
    )
    assert refused.status_code == 422, refused.text


async def test_a_bad_time_is_refused(client: AsyncClient) -> None:
    headers = await register_seller(client)
    await open_store(client, headers)
    for bad in ("9am", "09:70", "09:00"):
        response = await client.put(
            "/api/v1/seller/store",
            json={"hours": [hours(0, "09:00", bad)]},
            headers=headers,
        )
        assert response.status_code == 422, f"{bad} should not be accepted"


async def test_outside_its_hours_a_store_is_shut_to_customers(
    client: AsyncClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The whole point: no toggling, and browse, the store screen and checkout
    all agree about the clock."""
    headers = await register_seller(client)
    store = await open_store(client, headers)
    item = await add_item(client, headers)
    # Sundays only, 10:00–14:00.
    await set_hours(client, headers, [hours(6, "10:00", "14:00")])

    async def browse() -> list[dict]:
        listed = await client.get("/api/v1/stores", headers=auth_headers)
        assert listed.status_code == 200, listed.text
        return listed.json()

    _freeze(monkeypatch, at(6, 12))  # Sunday lunchtime — open
    assert [s["id"] for s in await browse()] == [store["id"]]
    detail = await client.get(f"/api/v1/stores/{store['id']}", headers=auth_headers)
    assert detail.status_code == 200, detail.text
    mine = (await client.get("/api/v1/seller/store", headers=headers)).json()
    assert mine["is_open_now"] is True
    assert mine["closes_next"] == sent(at(6, 14))

    _freeze(monkeypatch, at(6, 15))  # an hour after closing
    assert await browse() == []
    shut = await client.get(f"/api/v1/stores/{store['id']}", headers=auth_headers)
    assert shut.status_code == 404
    mine = (await client.get("/api/v1/seller/store", headers=headers)).json()
    assert mine["is_open"] is True, "the master switch is untouched"
    assert mine["is_open_now"] is False
    assert mine["opens_next"] == sent(at(13, 10))  # next Sunday

    ordered = await client.post(
        "/api/v1/orders",
        json=_order_payload(store["id"], item["id"]),
        headers=auth_headers,
    )
    assert ordered.status_code == 404, ordered.text


async def test_a_pause_expires_by_itself(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = await register_seller(client)
    await open_store(client, headers)
    await set_hours(
        client, headers, [hours(day, "08:00", "20:00") for day in range(7)]
    )

    _freeze(monkeypatch, at(2, 11))  # Wednesday, mid-service: sold out
    paused = await client.post("/api/v1/seller/store/pause", json={}, headers=headers)
    assert paused.status_code == 200, paused.text
    body = paused.json()
    assert body["is_open_now"] is False
    assert body["closed_until"] == sent(at(3, 8))  # tomorrow's opening
    assert body["opens_next"] == sent(at(3, 8))

    _freeze(monkeypatch, at(2, 19))  # still Wednesday, still paused
    assert (await client.get("/api/v1/seller/store", headers=headers)).json()[
        "is_open_now"
    ] is False

    _freeze(monkeypatch, at(3, 9))  # Thursday morning — back, unaided
    assert (await client.get("/api/v1/seller/store", headers=headers)).json()[
        "is_open_now"
    ] is True


async def test_a_pause_can_be_ended_early(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = await register_seller(client)
    await open_store(client, headers)
    await set_hours(
        client, headers, [hours(day, "08:00", "20:00") for day in range(7)]
    )
    _freeze(monkeypatch, at(2, 11))
    await client.post("/api/v1/seller/store/pause", json={}, headers=headers)

    resumed = await client.post("/api/v1/seller/store/resume", headers=headers)
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["closed_until"] is None
    assert resumed.json()["is_open_now"] is True


async def test_pausing_without_hours_needs_a_time(client: AsyncClient) -> None:
    headers = await register_seller(client)
    await open_store(client, headers)
    refused = await client.post("/api/v1/seller/store/pause", json={}, headers=headers)
    assert refused.status_code == 422, refused.text

    until = datetime.now(UTC) + timedelta(hours=2)
    accepted = await client.post(
        "/api/v1/seller/store/pause",
        json={"until": until.isoformat()},
        headers=headers,
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["is_open_now"] is False


async def test_reopening_by_hand_ends_a_pause(client: AsyncClient) -> None:
    headers = await register_seller(client)
    await open_store(client, headers)
    until = datetime.now(UTC) + timedelta(hours=2)
    await client.post(
        "/api/v1/seller/store/pause",
        json={"until": until.isoformat()},
        headers=headers,
    )
    reopened = await client.put(
        "/api/v1/seller/store", json={"is_open": True}, headers=headers
    )
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["closed_until"] is None
    assert reopened.json()["is_open_now"] is True


async def test_search_and_the_feed_follow_the_clock(
    client: AsyncClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Discovery reads stores through its own SQL, so it needs its own proof."""
    headers = await register_seller(client)
    await open_store(client, headers)
    await add_item(client, headers, name="Waakye")
    await set_hours(client, headers, [hours(6, "10:00", "14:00")])

    async def search() -> list[dict]:
        hits = await client.get(
            "/api/v1/discovery/search", params={"q": "Waakye"}, headers=auth_headers
        )
        assert hits.status_code == 200, hits.text
        return hits.json()

    async def feed() -> list[dict]:
        listed = await client.get("/api/v1/discovery/feed", headers=auth_headers)
        assert listed.status_code == 200, listed.text
        return listed.json()

    _freeze(monkeypatch, at(6, 12))
    assert len(await search()) == 1
    assert len(await feed()) == 1

    _freeze(monkeypatch, at(6, 15))
    assert await search() == []
    assert await feed() == []


# --- helpers ---------------------------------------------------------------


def _freeze(monkeypatch: pytest.MonkeyPatch, moment: datetime) -> None:
    """Move the clock the schedule is read against.

    Both the model property and the SQL filter go through ``hours.local_now``,
    which is exactly why they cannot disagree — patching the one function moves
    every reader together.
    """
    import app.modules.stores.hours as hours_module

    monkeypatch.setattr(hours_module, "local_now", lambda: moment)


def _order_payload(store_id: str, item_id: str) -> dict:
    return {
        "store_id": store_id,
        "items": [{"item_id": item_id, "quantity": 1}],
        "dropoff_address": "East Legon — A&C Mall, Accra",
        "dropoff_lat": 5.6360,
        "dropoff_lng": -0.1530,
        "recipient_name": "Ama Mensah",
        "recipient_phone": "+233209876543",
        "payment_method": "cash",
    }
