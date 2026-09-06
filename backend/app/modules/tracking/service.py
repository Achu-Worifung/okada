"""Builds the public tracking view from a delivery, redacting private data.

Keeping the redaction here — one place — means every field a tracking-link
holder can see is decided in a single, reviewable spot, rather than scattered
across the router.

It also computes each recipient's ETA. On a shared-rider multi-drop trip the
drops are visited in ``sequence`` order, so their arrival times must differ: the
estimate for each drop is the *cumulative* drive time along the remaining route
from the rider's current position, not one pickup→destination number shared by
everyone. The estimate is recomputed live (traffic-aware where the provider
supports it) and cached briefly so a page polling every few seconds doesn't
drive a routing call per fetch.
"""
from __future__ import annotations

import time
import uuid

from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.core.tenancy import active_tenant_id
from app.modules.deliveries.models import Delivery
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.enums import DeliveryStatus, StopStatus
from app.modules.fleet.schemas import PublicBrandingRead
from app.modules.riders.location_store import RiderLocationStore
from app.modules.tenants.models import Tenant
from app.modules.tenants.repository import TenantRepository
from app.modules.tracking.schemas import (
    PublicRider,
    PublicTrackingEvent,
    PublicTrackingRead,
    PublicTrackingStop,
)
from app.providers.maps.base import GeoPoint, GeoProvider

logger = get_logger(__name__)

# The rider is actively en route in these states, so an ETA is meaningful.
_LIVE_STATUSES = (
    DeliveryStatus.ACCEPTED,
    DeliveryStatus.PICKED_UP,
    DeliveryStatus.IN_TRANSIT,
)

# Brief per-delivery cache of the computed ETAs. Softens the routing calls when
# several recipients poll the same live trip; short enough that the numbers stay
# honest as the rider moves. Keyed by delivery id -> (expires_at, {key: minutes}).
_ETA_TTL_S = 20.0
_eta_cache: dict[uuid.UUID, tuple[float, dict[str, int]]] = {}


def _redact_name(name: str | None) -> str:
    """A display name safe to show a tracking-link holder: the first name and,
    if there is a surname, its initial — "Ama Mensah" -> "Ama M." A single name
    is left as-is; an empty one becomes a neutral placeholder."""
    if not name or not name.strip():
        return "Recipient"
    parts = name.strip().split()
    if len(parts) == 1:
        return parts[0]
    return f"{parts[0]} {parts[-1][0].upper()}."


def _reference(delivery_id: uuid.UUID) -> str:
    """A short, human-readable reference derived from the delivery id — what a
    sender would quote to a recipient. The full id remains the actual lookup
    key; this is only for display."""
    return f"SOMA-{delivery_id.hex[:8].upper()}"


class PublicTrackingService:
    def __init__(
        self,
        repository: DeliveryRepository,
        geo: GeoProvider | None = None,
        locations: RiderLocationStore | None = None,
    ) -> None:
        self._repository = repository
        self._geo = geo
        self._locations = locations

    async def get_public(self, delivery_id: uuid.UUID) -> PublicTrackingRead:
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("No delivery found for that tracking reference.")

        rider = None
        position = await self._live_position(delivery)
        if delivery.rider_id is not None:
            summary = await self._repository.get_rider_summary(delivery.rider_id)
            if summary is not None:
                name, vehicle, rating = summary
                rider = PublicRider(
                    name=_redact_name(name) if name else None,
                    vehicle=vehicle,
                    rating=rating,
                    lat=position.lat if position else None,
                    lng=position.lng if position else None,
                )

        etas = await self._etas(delivery, position)
        # The tenant is already bound — the route had to resolve it from the
        # delivery row to read the delivery at all — so this is a primary-key
        # read under it, not a second cross-tenant lookup.
        fleet = await TenantRepository(self._repository.session).get(
            active_tenant_id()
        )
        return self._build(delivery, rider, etas, fleet)

    # ----- rider position ---------------------------------------------------

    async def _live_position(self, delivery: Delivery) -> GeoPoint | None:
        """The assigned rider's current fix, read from the presence index.

        Only while *this* delivery is in flight: the trip is what entitles the
        link holder to the rider's whereabouts, so an idle rider between jobs is
        never exposed here. Redis being unavailable simply costs the dot, not
        the page.
        """
        if self._locations is None or delivery.rider_id is None:
            return None
        if delivery.status not in _LIVE_STATUSES:
            return None
        try:
            fix = await self._locations.position(delivery.rider_id)
        except Exception as exc:  # noqa: BLE001 - the dot is a nicety, never fatal
            logger.warning(
                "rider_position_unavailable", delivery_id=str(delivery.id), error=str(exc)
            )
            return None
        return _point(*fix) if fix is not None else None

    # ----- ETA computation --------------------------------------------------

    async def _etas(
        self, delivery: Delivery, position: GeoPoint | None = None
    ) -> dict[str, int]:
        """Cumulative arrival estimate (minutes) for each still-pending drop,
        keyed by ``"stop:{id}"`` for a waypoint and ``"final"`` for the delivery's
        own destination. Empty when the trip isn't live or geo isn't wired."""
        if self._geo is None or delivery.status not in _LIVE_STATUSES:
            return {}

        cached = _eta_cache.get(delivery.id)
        if cached is not None and cached[0] > time.monotonic():
            return cached[1]

        try:
            etas = await self._compute_etas(delivery, position)
        except Exception as exc:  # noqa: BLE001 - an ETA is a nicety, never fatal
            logger.warning("eta_compute_failed", delivery_id=str(delivery.id), error=str(exc))
            return {}

        _eta_cache[delivery.id] = (time.monotonic() + _ETA_TTL_S, etas)
        return etas

    async def _compute_etas(
        self, delivery: Delivery, position: GeoPoint | None
    ) -> dict[str, int]:
        assert self._geo is not None
        # The live fix when there is one; otherwise the last position the rider
        # reported with a status change, which at least beats guessing from the
        # pickup point.
        position = position or self._last_rider_position(delivery)
        origin = position or _point(delivery.pickup_lat, delivery.pickup_lng)

        # The route still ahead of the rider, in visiting order. Before pickup,
        # a rider with a known position must still reach the pickup point first,
        # so it leads the route as a timed-but-unkeyed leg. With no position we
        # already estimate from pickup, so there's nothing to prepend.
        legs: list[tuple[str | None, GeoPoint]] = []
        if delivery.status is DeliveryStatus.ACCEPTED and position is not None:
            legs.append((None, _point(delivery.pickup_lat, delivery.pickup_lng)))
        for stop in sorted(delivery.stops, key=lambda s: s.sequence):
            if stop.status is not StopStatus.DELIVERED:
                legs.append((f"stop:{stop.id}", _point(stop.dropoff_lat, stop.dropoff_lng)))
        if delivery.status is not DeliveryStatus.DELIVERED:
            legs.append(("final", _point(delivery.dropoff_lat, delivery.dropoff_lng)))

        etas: dict[str, int] = {}
        cumulative = 0.0
        prev = origin
        for key, point in legs:
            cumulative += await self._geo.travel_time_minutes(prev, point)
            if key is not None:
                etas[key] = max(1, round(cumulative))
            prev = point
        return etas

    @staticmethod
    def _last_rider_position(delivery: Delivery) -> GeoPoint | None:
        """The rider's last reported position, if the channel has carried one —
        the most recent event with coordinates. None when none has arrived yet."""
        for event in reversed(delivery.events):
            if event.lat is not None and event.lng is not None:
                return _point(event.lat, event.lng)
        return None

    # ----- assembly ---------------------------------------------------------

    @staticmethod
    def _build(
        delivery: Delivery,
        rider: PublicRider | None,
        etas: dict[str, int],
        fleet: Tenant | None = None,
    ) -> PublicTrackingRead:
        return PublicTrackingRead(
            fleet=PublicBrandingRead.from_tenant(fleet) if fleet else None,
            reference=_reference(delivery.id),
            status=delivery.status,
            package_size=delivery.package_size,
            pickup_address=delivery.pickup_address,
            pickup_lat=delivery.pickup_lat,
            pickup_lng=delivery.pickup_lng,
            dropoff_address=delivery.dropoff_address,
            dropoff_lat=delivery.dropoff_lat,
            dropoff_lng=delivery.dropoff_lng,
            recipient_name=_redact_name(delivery.recipient_name),
            scheduled_at=delivery.scheduled_at,
            created_at=delivery.created_at,
            eta_min=etas.get("final"),
            rider=rider,
            events=[
                PublicTrackingEvent(
                    status=event.status,
                    note=event.note,
                    lat=event.lat,
                    lng=event.lng,
                    created_at=event.created_at,
                )
                for event in delivery.events
            ],
            stops=[
                PublicTrackingStop(
                    sequence=stop.sequence,
                    dropoff_address=stop.dropoff_address,
                    dropoff_lat=stop.dropoff_lat,
                    dropoff_lng=stop.dropoff_lng,
                    recipient_name=_redact_name(stop.recipient_name),
                    status=stop.status,
                    delivered_at=stop.delivered_at,
                    eta_min=etas.get(f"stop:{stop.id}"),
                )
                for stop in delivery.stops
            ],
        )


def _point(lat: float, lng: float) -> GeoPoint:
    return GeoPoint(lat=lat, lng=lng, address="")
