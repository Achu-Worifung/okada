"""Turns domain events into push notifications for the right recipients."""
from __future__ import annotations

import uuid

from app.modules.deliveries.models import Delivery
from app.modules.enums import DeliveryStatus
from app.modules.notifications.fcm import FirebaseSender
from app.modules.notifications.repository import DeviceTokenRepository

# Sender-facing copy for each lifecycle change worth a push.
_STATUS_COPY: dict[DeliveryStatus, tuple[str, str]] = {
    DeliveryStatus.ACCEPTED: ("Rider on the way", "A rider accepted your delivery."),
    DeliveryStatus.PICKED_UP: ("Package picked up", "Your package is with the rider."),
    DeliveryStatus.IN_TRANSIT: ("In transit", "Your package is on the way."),
    DeliveryStatus.DELIVERED: ("Delivered", "Your package has been delivered."),
    DeliveryStatus.CANCELLED: ("Delivery cancelled", "Your delivery was cancelled."),
    DeliveryStatus.EXPIRED: (
        "No rider found",
        "We couldn't find a rider. Please try again.",
    ),
}


class NotificationService:
    """Implements the ``Notifier`` protocol against FCM + device tokens."""

    def __init__(
        self, repository: DeviceTokenRepository, sender: FirebaseSender
    ) -> None:
        self._repository = repository
        self._sender = sender

    async def notify_offer(self, rider_id: uuid.UUID, delivery: Delivery) -> None:
        tokens = await self._repository.tokens_for_user(rider_id)
        await self._sender.send(
            tokens,
            title="New delivery request",
            body=f"Pickup near {delivery.pickup_address}",
            data={
                "type": "offer",
                "delivery_id": str(delivery.id),
                "total_fare": str(delivery.total_fare),
                "channel": "delivery_offers",
            },
            android_channel_id="delivery_offers",
        )

    async def notify_status(self, delivery: Delivery) -> None:
        copy = _STATUS_COPY.get(delivery.status)
        if copy is None:
            return
        title, body = copy
        tokens = await self._repository.tokens_for_user(delivery.sender_id)
        await self._sender.send(
            tokens,
            title=title,
            body=body,
            data={
                "type": "status",
                "delivery_id": str(delivery.id),
                "status": delivery.status.value,
                "channel": "delivery_updates",
            },
            android_channel_id="delivery_updates",
        )
