"""Builds the public tracking view from a delivery, redacting private data.

Keeping the redaction here — one place — means every field a tracking-link
holder can see is decided in a single, reviewable spot, rather than scattered
across the router.
"""
from __future__ import annotations

import uuid

from app.core.exceptions import NotFoundError
from app.modules.deliveries.models import Delivery
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.tracking.schemas import (
    PublicRider,
    PublicTrackingEvent,
    PublicTrackingRead,
    PublicTrackingStop,
)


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
    def __init__(self, repository: DeliveryRepository) -> None:
        self._repository = repository

    async def get_public(self, delivery_id: uuid.UUID) -> PublicTrackingRead:
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("No delivery found for that tracking reference.")

        rider = None
        if delivery.rider_id is not None:
            summary = await self._repository.get_rider_summary(delivery.rider_id)
            if summary is not None:
                name, vehicle, rating = summary
                rider = PublicRider(
                    name=_redact_name(name) if name else None,
                    vehicle=vehicle,
                    rating=rating,
                )

        return self._build(delivery, rider)

    @staticmethod
    def _build(delivery: Delivery, rider: PublicRider | None) -> PublicTrackingRead:
        return PublicTrackingRead(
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
                    recipient_name=_redact_name(stop.recipient_name),
                    status=stop.status,
                    delivered_at=stop.delivered_at,
                )
                for stop in delivery.stops
            ],
        )
