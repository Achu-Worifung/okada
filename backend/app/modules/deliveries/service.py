"""Delivery orchestration — booking, lifecycle transitions and event publishing.

This service is the only place that knows how a delivery moves through its
lifecycle. It composes the pricing, geo, payment and tracking collaborators
(all injected as interfaces) rather than reaching into them directly.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.modules.deliveries.models import Delivery, DeliveryEvent, DeliveryStop
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.schemas import (
    DeliveryCreate,
    DeliveryRatingCreate,
    DeliveryStatusUpdate,
)
from app.modules.dispatch.dispatcher import Dispatcher, NullDispatcher
from app.modules.enums import (
    DELIVERY_TRANSITIONS,
    DeliveryStatus,
    PaymentStatus,
    StopStatus,
)
from app.modules.notifications.base import Notifier, NullNotifier
from app.modules.payments.service import PaymentService
from app.modules.pricing.service import PricingService
from app.modules.tracking.broadcaster import DeliveryBroadcaster, rider_channel
from app.modules.users.models import User
from app.providers.maps.base import GeoPoint, GeoProvider


def _email_for(sender: User) -> str:
    """Paystack requires a customer email; accounts are phone-only, so derive one."""
    digits = "".join(ch for ch in sender.phone if ch.isdigit())
    return f"{digits or sender.id.hex}@bokada.app"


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
        """Price the route, persist the delivery (+ any stops) and initiate payment."""
        # Full visiting order: pickup → each waypoint → the final destination.
        # For a single-drop delivery there are no waypoints, so this reduces to
        # the original pickup → dropoff leg.
        pickup = GeoPoint(payload.pickup_lat, payload.pickup_lng, payload.pickup_address)
        final = GeoPoint(payload.dropoff_lat, payload.dropoff_lng, payload.dropoff_address)
        waypoints = [
            GeoPoint(s.dropoff_lat, s.dropoff_lng, s.dropoff_address)
            for s in payload.additional_stops
        ]
        distance = await self._route_distance_km([pickup, *waypoints, final])
        fare = self._pricing.quote(distance)

        delivery = Delivery(
            sender_id=sender.id,
            pickup_address=payload.pickup_address,
            pickup_lat=payload.pickup_lat,
            pickup_lng=payload.pickup_lng,
            dropoff_address=payload.dropoff_address,
            dropoff_lat=payload.dropoff_lat,
            dropoff_lng=payload.dropoff_lng,
            package_size=payload.package_size,
            package_description=payload.package_description,
            recipient_name=payload.recipient_name,
            recipient_phone=payload.recipient_phone,
            scheduled_at=payload.scheduled_at,
            status=DeliveryStatus.PENDING,
            base_fare=fare.base_fare,
            distance_km=fare.distance_km,
            distance_fee=fare.distance_fee,
            service_fee=fare.service_fee,
            total_fare=fare.total_fare,
            payment_method=payload.payment_method,
            payment_status=PaymentStatus.PENDING,
        )
        await self._repository.add(delivery)

        for index, stop in enumerate(payload.additional_stops):
            await self._repository.add_stop(
                DeliveryStop(
                    delivery_id=delivery.id,
                    sequence=index,
                    dropoff_address=stop.dropoff_address,
                    dropoff_lat=stop.dropoff_lat,
                    dropoff_lng=stop.dropoff_lng,
                    recipient_name=stop.recipient_name,
                    recipient_phone=stop.recipient_phone,
                    package_size=stop.package_size,
                    package_description=stop.package_description,
                    status=StopStatus.PENDING,
                )
            )

        payment = await self._payments.charge(
            delivery_id=delivery.id,
            method=payload.payment_method,
            amount=fare.total_fare,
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
        return delivery

    async def list_for_sender(
        self, sender_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[Delivery]:
        return await self._repository.list_for_sender(sender_id, limit=limit, offset=offset)

    async def get_active_for_rider(self, rider_id: uuid.UUID) -> Delivery | None:
        """The rider's current in-progress job — lets a cold-restarted app re-hydrate."""
        return await self._repository.get_active_for_rider(rider_id)

    async def list_for_rider(
        self, rider_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[Delivery]:
        return await self._repository.list_for_rider(rider_id, limit=limit, offset=offset)

    async def earnings_for_rider(self, rider_id: uuid.UUID) -> tuple[int, float]:
        return await self._repository.earnings_for_rider(rider_id)

    async def cancel(self, delivery_id: uuid.UUID, sender_id: uuid.UUID) -> Delivery:
        delivery = await self.get_for_sender(delivery_id, sender_id)
        rider_id = delivery.rider_id
        cancelled = await self._transition(
            delivery,
            DeliveryStatusUpdate(status=DeliveryStatus.CANCELLED, note="Cancelled by sender"),
        )
        if rider_id is not None:
            # The assigned rider isn't on the sender's tracking channel — tell them
            # directly so their job screen doesn't keep waiting on a dead delivery.
            await self._broadcaster.publish_channel(
                rider_channel(rider_id),
                {"type": "cancel", "delivery_id": str(delivery_id)},
            )
        return cancelled

    async def rate(
        self, delivery_id: uuid.UUID, sender_id: uuid.UUID, payload: DeliveryRatingCreate
    ) -> Delivery:
        delivery = await self.get_for_sender(delivery_id, sender_id)
        if delivery.status is not DeliveryStatus.DELIVERED:
            raise ConflictError("Can only rate a delivered order.")
        if delivery.rating is not None:
            raise ConflictError("This delivery has already been rated.")
        delivery.rating = payload.rating
        delivery.rating_note = payload.note
        await self._repository.save(delivery)
        return await self._reload(delivery_id)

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
        """Advance the lifecycle as the assigned rider (picked_up → … → delivered)."""
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.rider_id != rider_id:
            raise ForbiddenError("You are not the rider for this delivery.")
        return await self._transition(delivery, payload)

    async def complete_stop(
        self, delivery_id: uuid.UUID, rider_id: uuid.UUID, stop_id: uuid.UUID
    ) -> Delivery:
        """Mark one waypoint drop-off delivered (the assigned rider, mid-route)."""
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.rider_id != rider_id:
            raise ForbiddenError("You are not the rider for this delivery.")
        if delivery.status not in (DeliveryStatus.PICKED_UP, DeliveryStatus.IN_TRANSIT):
            raise ConflictError("The delivery isn't out for delivery yet.")

        stop = next((s for s in delivery.stops if s.id == stop_id), None)
        if stop is None:
            raise NotFoundError("Stop not found.")
        if stop.status is StopStatus.DELIVERED:
            return delivery  # idempotent

        stop.status = StopStatus.DELIVERED
        stop.delivered_at = datetime.now(UTC)
        await self._repository.session.flush()

        remaining = sum(1 for s in delivery.stops if s.status is StopStatus.PENDING)
        await self._broadcaster.publish(
            delivery.id,
            {
                "type": "stop_delivered",
                "delivery_id": str(delivery.id),
                "stop_id": str(stop.id),
                "sequence": stop.sequence,
                "stops_remaining": remaining,
            },
        )
        return await self._reload(delivery.id)

    # ----- internal helpers -------------------------------------------------

    async def _route_distance_km(self, points: list[GeoPoint]) -> float:
        """Total road distance along an ordered list of points (sum of legs)."""
        total = 0.0
        for a, b in zip(points, points[1:], strict=False):
            total += await self._geo.distance_km(a, b)
        return round(total, 2)

    async def _transition(self, delivery: Delivery, payload: DeliveryStatusUpdate) -> Delivery:
        allowed = DELIVERY_TRANSITIONS[delivery.status]
        if payload.status not in allowed:
            raise ConflictError(
                f"Cannot move delivery from {delivery.status} to {payload.status}.",
                details={"from": delivery.status, "to": payload.status},
            )
        # The final destination can't be completed until every earlier stop is.
        if payload.status is DeliveryStatus.DELIVERED and any(
            s.status is StopStatus.PENDING for s in delivery.stops
        ):
            raise ConflictError(
                "Deliver all earlier stops before completing this delivery."
            )
        delivery.status = payload.status
        if payload.status is DeliveryStatus.DELIVERED:
            delivery.payment_status = PaymentStatus.PAID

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

    async def _reload(self, delivery_id: uuid.UUID) -> Delivery:
        delivery = await self._repository.get_with_events(delivery_id)
        assert delivery is not None  # just written in this session
        return delivery
