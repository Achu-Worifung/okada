"""Resolving an address the cheapest way that still gets it right.

The cascade is where most of the C1 saving actually lives, and not in the
obvious place. Swapping Google for Photon takes the geocode line to zero, but
the bigger lever is that a courier delivers to the same pharmacy every week and
we should pay to find it **once, ever**.

So these tests are mostly about *not* calling things: the address book before the
cache, the cache before the network, the network before anything paid, and the
paid step not at all unless somebody configured it.
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.metering.geocoding import normalise
from app.providers.maps.base import GeoPoint, PlaceSuggestion
from app.providers.maps.cascade import (
    CascadeGeoProvider,
    looks_like_digital_address,
)

_OSU = PlaceSuggestion(
    place_id="osm:5.556,-0.182:Osu Oxford Street, Accra",
    title="Osu Oxford Street",
    subtitle="Accra",
)


class RecordingGeocoder:
    """A geocoder that counts how often it was asked."""

    def __init__(self, results: list[PlaceSuggestion] | None = None) -> None:
        self.results = results if results is not None else [_OSU]
        self.calls = 0

    async def autocomplete(self, query, *, near=None):
        self.calls += 1
        return list(self.results)

    async def resolve(self, place_id: str) -> GeoPoint:
        return GeoPoint(lat=5.556, lng=-0.182, address="Osu")

    async def distance_km(self, origin, destination):
        return 1.0

    async def distance_km_many(self, origin, destinations):
        return [1.0] * len(destinations)

    async def route(self, origin, destination):
        return [origin, destination]

    async def travel_time_minutes(self, origin, destination):
        return 5.0


class DictCache:
    """An in-memory stand-in for the real store.

    Uses the production ``normalise`` rather than its own idea of it: a double
    that normalises differently from the thing it stands for tests the double.
    """

    def __init__(self) -> None:
        self.stored: dict[str, PlaceSuggestion] = {}
        self.reads = 0

    async def get(self, query):
        self.reads += 1
        return self.stored.get(normalise(query))

    async def put(self, query, suggestion, *, source, confidence):
        self.stored[normalise(query)] = suggestion


class DictBook:
    def __init__(self, entries: dict[str, PlaceSuggestion] | None = None) -> None:
        self.entries = entries or {}

    async def search(self, query):
        hit = self.entries.get(normalise(query))
        return [hit] if hit else []


class RecordingDigital:
    def __init__(self, result: PlaceSuggestion | None = _OSU) -> None:
        self.result = result
        self.calls = 0

    async def resolve(self, code):
        self.calls += 1
        return self.result


# -- the format -------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    ["GA-183-9812", "ga-183-9812", "GA 183 9812", "GA1839812", "AK-039-5028"],
)
def test_a_digital_address_is_recognised_however_it_is_typed(value: str) -> None:
    """People type these with dashes, spaces or nothing. Refusing the format
    over a hyphen would defeat the point of supporting it."""
    assert looks_like_digital_address(value) is True


@pytest.mark.parametrize(
    "value",
    ["Osu Oxford Street", "Accra", "", "12345", "GA-1-2", "A-183-9812"],
)
def test_free_text_is_not_mistaken_for_a_digital_address(value: str) -> None:
    assert looks_like_digital_address(value) is False


# -- the order --------------------------------------------------------------


async def test_the_address_book_answers_before_anything_costs_anything() -> None:
    """A courier's regular drops are places a geocoder guesses at and a
    dispatcher knows exactly."""
    free = RecordingGeocoder()
    cache = DictCache()
    cascade = CascadeGeoProvider(
        free, address_book=DictBook({"the pharmacy": _OSU}), cache=cache
    )

    assert await cascade.autocomplete("The Pharmacy") == [_OSU]
    assert free.calls == 0, "the network was consulted for an address we knew"
    assert cache.reads == 0, "the book comes before the cache"


async def test_the_second_lookup_of_an_address_is_free() -> None:
    """The largest lever in the slice: pay once, ever."""
    free = RecordingGeocoder()
    cascade = CascadeGeoProvider(free, cache=DictCache())

    first = await cascade.autocomplete("Osu Oxford Street")
    second = await cascade.autocomplete("Osu Oxford Street")

    assert first == second
    assert free.calls == 1, "we paid twice for one address"


async def test_the_cache_ignores_how_the_address_was_typed() -> None:
    """"Osu Oxford St" and " osu  oxford st " are one place."""
    free = RecordingGeocoder()
    cascade = CascadeGeoProvider(free, cache=DictCache())

    await cascade.autocomplete("Osu Oxford Street")
    await cascade.autocomplete("  osu   oxford street ")
    assert free.calls == 1


async def test_a_digital_address_goes_to_the_digital_resolver() -> None:
    free = RecordingGeocoder()
    digital = RecordingDigital()
    cascade = CascadeGeoProvider(free, cache=DictCache(), digital=digital)

    assert await cascade.autocomplete("GA-183-9812") == [_OSU]
    assert digital.calls == 1
    assert free.calls == 0


async def test_free_text_never_reaches_the_digital_resolver() -> None:
    digital = RecordingDigital()
    cascade = CascadeGeoProvider(
        RecordingGeocoder(), cache=DictCache(), digital=digital
    )
    await cascade.autocomplete("Osu Oxford Street")
    assert digital.calls == 0


async def test_an_unresolvable_code_falls_through_to_free_text() -> None:
    """A code that resolves to nothing is usually a mistyped one, and Photon may
    still find the place by name. Failing the booking instead would be a worse
    answer than a slightly wrong pin."""
    free = RecordingGeocoder()
    digital = RecordingDigital(result=None)
    cascade = CascadeGeoProvider(free, cache=DictCache(), digital=digital)

    assert await cascade.autocomplete("GA-183-9812") == [_OSU]
    assert digital.calls == 1
    assert free.calls == 1


async def test_a_digital_address_is_cached_so_it_is_resolved_once() -> None:
    """A code maps to a fixed 5m square, so unlike a business name it can never
    go stale — which is what makes caching it permanently correct."""
    digital = RecordingDigital()
    cascade = CascadeGeoProvider(
        RecordingGeocoder(), cache=DictCache(), digital=digital
    )
    await cascade.autocomplete("GA-183-9812")
    await cascade.autocomplete("GA-183-9812")
    assert digital.calls == 1


# -- the paid step ----------------------------------------------------------


async def test_nothing_escalates_when_no_paid_key_is_configured() -> None:
    """The default. Free tiers cover many times our volume, so the paid step is
    there for the day a fleet complains — not for routine traffic."""
    free = RecordingGeocoder(results=[])
    cascade = CascadeGeoProvider(free, cache=DictCache())
    assert await cascade.autocomplete("nowhere at all") == []


async def test_a_miss_escalates_only_after_the_free_stack_has_tried() -> None:
    free = RecordingGeocoder(results=[])
    paid = RecordingGeocoder()
    cascade = CascadeGeoProvider(free, cache=DictCache(), paid=paid)

    assert await cascade.autocomplete("somewhere obscure") == [_OSU]
    assert free.calls == 1, "the free stack must be asked first"
    assert paid.calls == 1


async def test_a_hit_never_escalates() -> None:
    free = RecordingGeocoder()
    paid = RecordingGeocoder()
    cascade = CascadeGeoProvider(free, cache=DictCache(), paid=paid)

    await cascade.autocomplete("Osu Oxford Street")
    assert paid.calls == 0, "we paid for an address the free stack had found"


async def test_an_escalated_answer_is_cached_so_a_hard_address_is_paid_for_once(
) -> None:
    """What makes the paid step affordable at all."""
    free = RecordingGeocoder(results=[])
    paid = RecordingGeocoder()
    cascade = CascadeGeoProvider(free, cache=DictCache(), paid=paid)

    await cascade.autocomplete("somewhere obscure")
    await cascade.autocomplete("somewhere obscure")
    assert paid.calls == 1


# -- routing never cascades -------------------------------------------------


async def test_routing_goes_straight_to_the_free_router() -> None:
    """OSRM is free and good, so there is nothing to avoid and nothing to
    escalate to."""
    free = RecordingGeocoder()
    cascade = CascadeGeoProvider(free, cache=DictCache(), paid=RecordingGeocoder())
    a = GeoPoint(lat=5.5, lng=-0.1, address="a")
    b = GeoPoint(lat=5.6, lng=-0.2, address="b")

    assert await cascade.distance_km(a, b) == 1.0
    assert await cascade.travel_time_minutes(a, b) == 5.0
    assert await cascade.route(a, b) == [a, b]
    assert await cascade.distance_km_many(a, [b, b]) == [1.0, 1.0]


# -- the cache is per fleet -------------------------------------------------


async def test_one_fleets_cached_addresses_are_invisible_to_another(
    sessionmaker: async_sessionmaker[AsyncSession], rival_tenant: uuid.UUID
) -> None:
    """The addresses a fleet delivers to are its customer list. A rival must not
    be able to probe for them, and must not get its geocoding subsidised by
    them either."""
    from app.core.tenancy import DEFAULT_TENANT_ID, current_tenant_id
    from app.modules.metering.geocoding import GeocodeCacheStore

    token = current_tenant_id.set(DEFAULT_TENANT_ID)
    try:
        async with sessionmaker() as session:
            await GeocodeCacheStore(session).put(
                "Osu Oxford Street", _OSU, source="photon", confidence=1.0
            )
            await session.commit()
    finally:
        current_tenant_id.reset(token)

    token = current_tenant_id.set(rival_tenant)
    try:
        async with sessionmaker() as session:
            found = await GeocodeCacheStore(session).get("Osu Oxford Street")
    finally:
        current_tenant_id.reset(token)
    assert found is None, "a rival read our address book"

    token = current_tenant_id.set(DEFAULT_TENANT_ID)
    try:
        async with sessionmaker() as session:
            ours = await GeocodeCacheStore(session).get("Osu Oxford Street")
    finally:
        current_tenant_id.reset(token)
    assert ours is not None, "and we lost our own"
