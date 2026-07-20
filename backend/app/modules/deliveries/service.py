"""Delivery orchestration — booking, lifecycle transitions and event publishing.

This service is the only place that knows how a delivery moves through its
lifecycle. It composes the pricing, geo, payment and tracking collaborators
(all injected as interfaces) rather than reaching into them directly.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.modules.deliveries.models import Delivery, DeliveryEvent, DeliveryRating
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.schemas import DeliveryCreate, DeliveryStatusUpdate
from app.modules.dispatch.dispatcher import Dispatcher, NullDispatcher
from app.modules.enums import (
    DELIVERY_TRANSITIONS,
    DeliveryStatus,
    PaymentStatus,
)
from app.modules.notifications.base import Notifier, NullNotifier
from app.modules.payments.service import PaymentService
from app.modules.pricing.service import PricingService
from app.modules.tracking.broadcaster import DeliveryBroadcaster
from app.modules.users.models import User
from app.providers.maps.base import GeoPoint, GeoProvider


@dataclass(frozen=True)
class RiderEarnings:
    """A rider's completed-work summary plus the delivered jobs behind it."""

    total_earned: float
    deliveries_completed: int
    average_rating: float | None
    rating_count: int
    deliveries: list[Delivery]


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
        """Price the route, persist the delivery and initiate payment."""
        distance = await self._geo.distance_km(
            GeoPoint(payload.pickup_lat, payload.pickup_lng, payload.pickup_address),
            GeoPoint(payload.dropoff_lat, payload.dropoff_lng, payload.dropoff_address),
        )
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

    async def get_for_rider(self, delivery_id: uuid.UUID, rider_id: uuid.UUID) -> Delivery:
        """Fetch a delivery the given rider is assigned to (re-hydration after a
        cold restart — the sender-only ``get_for_sender`` would 403 a rider)."""
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.rider_id != rider_id:
            raise ForbiddenError("You are not the rider for this delivery.")
        return delivery

    async def active_for_rider(self, rider_id: uuid.UUID) -> Delivery | None:
        """The rider's current in-progress delivery, if any — lets the rider app
        resume a job it wasn't handed the id for (e.g. relaunched from scratch)."""
        return await self._repository.get_active_for_rider(rider_id, with_events=True)

    async def earnings_for_rider(
        self, rider_id: uuid.UUID, *, limit: int, offset: int
    ) -> RiderEarnings:
        """The rider's earnings summary + their completed deliveries (paginated)."""
        total, completed = await self._repository.rider_earnings_totals(rider_id)
        average, rating_count = await self._repository.rider_rating_summary(rider_id)
        deliveries = await self._repository.list_completed_for_rider(
            rider_id, limit=limit, offset=offset
        )
        return RiderEarnings(
            total_earned=total,
            deliveries_completed=completed,
            average_rating=average,
            rating_count=rating_count,
            deliveries=deliveries,
        )

    async def rate(
        self,
        delivery_id: uuid.UUID,
        sender_id: uuid.UUID,
        *,
        stars: int,
        comment: str | None,
    ) -> DeliveryRating:
        """Record (or update) the sender's rating of the rider for a completed
        delivery. One rating per delivery — re-rating overwrites it."""
        delivery = await self.get_for_sender(delivery_id, sender_id)
        if delivery.status is not DeliveryStatus.DELIVERED:
            raise ConflictError("You can only rate a completed delivery.")
        if delivery.rider_id is None:
            raise ConflictError("This delivery had no rider to rate.")

        existing = await self._repository.get_rating(delivery_id)
        if existing is not None:
            existing.stars = stars
            existing.comment = comment
            return existing
        return await self._repository.add_rating(
            DeliveryRating(
                delivery_id=delivery_id,
                rider_id=delivery.rider_id,
                sender_id=sender_id,
                stars=stars,
                comment=comment,
            )
        )

    async def list_for_sender(
        self, sender_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[Delivery]:
        return await self._repository.list_for_sender(sender_id, limit=limit, offset=offset)

    async def cancel(self, delivery_id: uuid.UUID, sender_id: uuid.UUID) -> Delivery:
        delivery = await self.get_for_sender(delivery_id, sender_id)
        return await self._transition(
            delivery, DeliveryStatusUpdate(status=DeliveryStatus.CANCELLED, note="Cancelled by sender")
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
        """Advance the lifecycle as the assigned rider (picked_up → … → delivered)."""
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.rider_id != rider_id:
            raise ForbiddenError("You are not the rider for this delivery.")
        return await self._transition(delivery, payload)

    # ----- internal helpers -------------------------------------------------

    async def _transition(self, delivery: Delivery, payload: DeliveryStatusUpdate) -> Delivery:
        allowed = DELIVERY_TRANSITIONS[delivery.status]
        if payload.status not in allowed:
            raise ConflictError(
                f"Cannot move delivery from {delivery.status} to {payload.status}.",
                details={"from": delivery.status, "to": payload.status},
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
