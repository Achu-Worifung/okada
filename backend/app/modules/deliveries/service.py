"""Delivery orchestration — booking, lifecycle transitions and event publishing.

This service is the only place that knows how a delivery moves through its
lifecycle. It composes the pricing, geo, payment and tracking collaborators
(all injected as interfaces) rather than reaching into them directly.

A delivery is one okada trip carrying one or more packages, each with its own
drop-off. The trip picks up once, then makes a round of stops; each package is
tracked independently (``pending`` → ``in_transit`` → ``delivered``) so a
sender always knows "your package is N stops away" even while other items on
the same trip are still out.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.modules.deliveries.models import Delivery, DeliveryEvent, Package
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.schemas import (
    DeliveryCreate,
    DeliveryStatusUpdate,
    PackageStatusUpdate,
)
from app.modules.dispatch.dispatcher import Dispatcher, NullDispatcher
from app.modules.enums import (
    DELIVERY_TRANSITIONS,
    PACKAGE_TRANSITIONS,
    DeliveryStatus,
    PackageStatus,
    PaymentStatus,
)
from app.modules.notifications.base import Notifier, NullNotifier
from app.modules.payments.service import PaymentService
from app.modules.pricing.service import PricingService
from app.modules.tracking.broadcaster import DeliveryBroadcaster
from app.modules.users.models import User
from app.providers.maps.base import GeoPoint, GeoProvider


def _email_for(sender: User) -> str:
    """Paystack requires a customer email; accounts are phone-only, so derive one."""
    digits = "".join(ch for ch in sender.phone if ch.isdigit())
    return f"{digits or sender.id.hex}@bokada.app"


def _annotate_stops_away(delivery: Delivery) -> None:
    """Attach a transient ``stops_away`` to each package for response building.

    0 = next stop, 1 = one stop after that, ... None = the trip hasn't picked
    up yet so no package is en route. Cancelled/expired/delivered trips report
    no remaining stops.
    """
    started = delivery.status in (DeliveryStatus.PICKED_UP, DeliveryStatus.IN_TRANSIT)
    ahead = 0
    for package in sorted(delivery.packages, key=lambda p: p.sequence):
        if not started or package.status is PackageStatus.DELIVERED:
            package.stops_away = None if not started else 0
        else:
            package.stops_away = ahead
            ahead += 1


class DeliveryService:
    def __init__(
        self,
        *,
        repository: DeliveryRepository,
        pricing: PricingService,
        geo: GeoProvider,
        payments: PaymentService,
        broadcaster: DeliveryBroadcaster,
        dispatcher: Dispatcher | None = None,
        notifier: Notifier | None = None,
    ) -> None:
        self._repository = repository
        self._pricing = pricing
        self._geo = geo
        self._payments = payments
        self._broadcaster = broadcaster
        self._dispatcher = dispatcher or NullDispatcher()
        self._notifier = notifier or NullNotifier()

    async def create(self, sender: User, payload: DeliveryCreate) -> Delivery:
        """Price every leg (pickup → each drop-off), persist the trip and its
        packages, and initiate payment for the combined fare."""
        pickup = GeoPoint(payload.pickup_lat, payload.pickup_lng, payload.pickup_address)

        legs = []
        for item in payload.packages:
            dropoff = GeoPoint(item.dropoff_lat, item.dropoff_lng, item.dropoff_address)
            distance = await self._geo.distance_km(pickup, dropoff)
            legs.append((item, self._pricing.quote(distance)))

        delivery = Delivery(
            sender_id=sender.id,
            pickup_address=payload.pickup_address,
            pickup_lat=payload.pickup_lat,
            pickup_lng=payload.pickup_lng,
            scheduled_at=payload.scheduled_at,
            status=DeliveryStatus.PENDING,
            base_fare=round(sum(f.base_fare for _, f in legs), 2),
            distance_km=round(sum(f.distance_km for _, f in legs), 2),
            distance_fee=round(sum(f.distance_fee for _, f in legs), 2),
            service_fee=round(sum(f.service_fee for _, f in legs), 2),
            total_fare=round(sum(f.total_fare for _, f in legs), 2),
            payment_method=payload.payment_method,
            payment_status=PaymentStatus.PENDING,
        )
        await self._repository.add(delivery)

        for sequence, (item, fare) in enumerate(legs):
            await self._repository.add_package(
                Package(
                    delivery_id=delivery.id,
                    sequence=sequence,
                    dropoff_address=item.dropoff_address,
                    dropoff_lat=item.dropoff_lat,
                    dropoff_lng=item.dropoff_lng,
                    package_size=item.package_size,
                    package_description=item.package_description,
                    recipient_name=item.recipient_name,
                    recipient_phone=item.recipient_phone,
                    fare=fare.total_fare,
                    distance_km=fare.distance_km,
                    status=PackageStatus.PENDING,
                )
            )

        payment = await self._payments.charge(
            delivery_id=delivery.id,
            method=payload.payment_method,
            amount=delivery.total_fare,
            payer_email=_email_for(sender),
        )
        delivery.payment_status = payment.status

        await self._append_event(delivery, DeliveryStatus.PENDING, note="Delivery requested")

        # Hand off to the dispatch pipeline. Scheduled deliveries are dispatched at
        # their scheduled time; immediate ones right away.
        self._dispatcher.enqueue_dispatch(delivery.id, eta=delivery.scheduled_at)

        return await self._reload(delivery.id)

    async def accept(self, delivery_id: uuid.UUID, rider_id: uuid.UUID) -> Delivery:
        """Assign a rider and move PENDING → ACCEPTED (called once an offer is won)."""
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.status is not DeliveryStatus.PENDING:
            raise ConflictError("Delivery is no longer awaiting a rider.")
        delivery.rider_id = rider_id
        return await self._transition(
            delivery, DeliveryStatusUpdate(status=DeliveryStatus.ACCEPTED, note="Rider assigned")
        )

    async def expire(self, delivery_id: uuid.UUID) -> Delivery | None:
        """Move PENDING → EXPIRED when no rider was found. No-op if already resolved."""
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None or delivery.status is not DeliveryStatus.PENDING:
            return None
        return await self._transition(
            delivery,
            DeliveryStatusUpdate(status=DeliveryStatus.EXPIRED, note="No rider available"),
        )

    async def get_for_sender(self, delivery_id: uuid.UUID, sender_id: uuid.UUID) -> Delivery:
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.sender_id != sender_id:
            raise ForbiddenError("You do not have access to this delivery.")
        _annotate_stops_away(delivery)
        return delivery

    async def list_for_sender(
        self, sender_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[Delivery]:
        deliveries = await self._repository.list_for_sender(sender_id, limit=limit, offset=offset)
        for delivery in deliveries:
            _annotate_stops_away(delivery)
        return deliveries

    async def cancel(self, delivery_id: uuid.UUID, sender_id: uuid.UUID) -> Delivery:
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.sender_id != sender_id:
            raise ForbiddenError("You do not have access to this delivery.")
        return await self._transition(
            delivery,
            DeliveryStatusUpdate(status=DeliveryStatus.CANCELLED, note="Cancelled by sender"),
        )

    async def update_status(
        self, delivery_id: uuid.UUID, payload: DeliveryStatusUpdate
    ) -> Delivery:
        """Advance the lifecycle (unauthorized demo shim; debug builds only)."""
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        return await self._transition(delivery, payload)

    async def advance_by_rider(
        self,
        delivery_id: uuid.UUID,
        rider_id: uuid.UUID,
        payload: DeliveryStatusUpdate,
    ) -> Delivery:
        """Advance the trip lifecycle as the assigned rider.

        ``picked_up``/``in_transit`` bulk-flip every package to IN_TRANSIT (the
        rider now has everything). ``delivered`` is reached automatically once
        every package has been delivered individually — see
        :meth:`deliver_package` — and is rejected here if items are still out.
        """
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.rider_id != rider_id:
            raise ForbiddenError("You are not the rider for this delivery.")
        return await self._transition(delivery, payload)

    async def deliver_package(
        self,
        delivery_id: uuid.UUID,
        rider_id: uuid.UUID,
        package_id: uuid.UUID,
        payload: PackageStatusUpdate,
    ) -> Delivery:
        """The assigned rider marks one package delivered at its drop-off.

        Once every package on the trip is delivered, the trip itself
        auto-advances to DELIVERED.
        """
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.rider_id != rider_id:
            raise ForbiddenError("You are not the rider for this delivery.")
        return await self._update_package(delivery, package_id, payload)

    async def update_package_status(
        self, delivery_id: uuid.UUID, package_id: uuid.UUID, payload: PackageStatusUpdate
    ) -> Delivery:
        """Advance one package's status (unauthorized demo shim; debug builds only)."""
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        return await self._update_package(delivery, package_id, payload)

    async def _update_package(
        self, delivery: Delivery, package_id: uuid.UUID, payload: PackageStatusUpdate
    ) -> Delivery:
        package = next((p for p in delivery.packages if p.id == package_id), None)
        if package is None:
            raise NotFoundError("Package not found on this delivery.")

        allowed = PACKAGE_TRANSITIONS[package.status]
        if payload.status not in allowed:
            raise ConflictError(
                f"Cannot move package from {package.status} to {payload.status}.",
                details={"from": package.status, "to": payload.status},
            )
        package.status = payload.status
        if payload.status is PackageStatus.DELIVERED:
            package.delivered_at = datetime.now(UTC)

        await self._repository.session.flush()
        await self._broadcast_package(delivery, package, payload.note)

        if payload.status is PackageStatus.DELIVERED and all(
            p.status is PackageStatus.DELIVERED for p in delivery.packages
        ):
            return await self._transition(
                delivery,
                DeliveryStatusUpdate(
                    status=DeliveryStatus.DELIVERED, note="All packages delivered"
                ),
            )

        return await self._reload(delivery.id)

    # ----- internal helpers -------------------------------------------------

    async def _transition(self, delivery: Delivery, payload: DeliveryStatusUpdate) -> Delivery:
        allowed = DELIVERY_TRANSITIONS[delivery.status]
        if payload.status not in allowed:
            raise ConflictError(
                f"Cannot move delivery from {delivery.status} to {payload.status}.",
                details={"from": delivery.status, "to": payload.status},
            )
        if payload.status is DeliveryStatus.DELIVERED and any(
            p.status is not PackageStatus.DELIVERED for p in delivery.packages
        ):
            raise ConflictError("Deliver every package individually before completing the trip.")

        delivery.status = payload.status
        if payload.status is DeliveryStatus.DELIVERED:
            delivery.payment_status = PaymentStatus.PAID
        if payload.status in (DeliveryStatus.PICKED_UP, DeliveryStatus.IN_TRANSIT):
            for package in delivery.packages:
                if package.status is PackageStatus.PENDING:
                    package.status = PackageStatus.IN_TRANSIT
                    await self._broadcast_package(delivery, package, "Out for delivery")

        await self._append_event(
            delivery, payload.status, lat=payload.lat, lng=payload.lng, note=payload.note
        )
        await self._notifier.notify_status(delivery)  # best-effort sender push
        return await self._reload(delivery.id)

    async def _append_event(
        self,
        delivery: Delivery,
        status: DeliveryStatus,
        *,
        lat: float | None = None,
        lng: float | None = None,
        note: str | None = None,
    ) -> None:
        event = DeliveryEvent(
            delivery_id=delivery.id, status=status, lat=lat, lng=lng, note=note
        )
        await self._repository.add_event(event)
        await self._broadcaster.publish(
            delivery.id,
            {
                "type": "event",
                "delivery_id": str(delivery.id),
                "status": status.value,
                "lat": lat,
                "lng": lng,
                "note": note,
                "created_at": event.created_at.isoformat() if event.created_at else None,
            },
        )

    async def _broadcast_package(
        self, delivery: Delivery, package: Package, note: str | None
    ) -> None:
        _annotate_stops_away(delivery)
        await self._broadcaster.publish(
            delivery.id,
            {
                "type": "package_event",
                "delivery_id": str(delivery.id),
                "package_id": str(package.id),
                "tracking_code": package.tracking_code,
                "status": package.status.value,
                "stops_away": package.stops_away,
                "note": note,
                "delivered_at": package.delivered_at.isoformat() if package.delivered_at else None,
            },
        )

    async def _reload(self, delivery_id: uuid.UUID) -> Delivery:
        delivery = await self._repository.get_with_events(delivery_id)
        assert delivery is not None  # just written in this session
        _annotate_stops_away(delivery)
        return delivery
