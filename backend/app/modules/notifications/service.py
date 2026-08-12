"""Turns domain events into push notifications for the right recipients."""
from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.deliveries.models import Delivery
from app.modules.enums import DeliveryStatus
from app.modules.notifications.base import Notifier
from app.modules.notifications.fcm import FirebaseSender
from app.modules.notifications.models import Notification
from app.modules.notifications.repository import (
    DeviceTokenRepository,
    NotificationRepository,
)

if TYPE_CHECKING:
    from app.modules.orders.models import Order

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

    async def notify_order_status(
        self, customer_id: uuid.UUID, order: Order, *, title: str, body: str
    ) -> None:
        tokens = await self._repository.tokens_for_user(customer_id)
        await self._sender.send(
            tokens,
            title=title,
            body=body,
            data={
                "type": "order",
                "order_id": str(order.id),
                "channel": "order_updates",
            },
            android_channel_id="order_updates",
        )

    async def notify_milestone(
        self, user_id: uuid.UUID, *, title: str, body: str
    ) -> None:
        tokens = await self._repository.tokens_for_user(user_id)
        await self._sender.send(
            tokens,
            title=title,
            body=body,
            data={"type": "milestone", "channel": "announcements"},
            android_channel_id="announcements",
        )

    async def notify_document_expiring(
        self, user_id: uuid.UUID, *, title: str, body: str
    ) -> None:
        tokens = await self._repository.tokens_for_user(user_id)
        await self._sender.send(
            tokens,
            title=title,
            body=body,
            data={"type": "document_expiry", "channel": "announcements"},
            android_channel_id="announcements",
        )


class InboxNotifier:
    """Persists every notification to the recipient's in-app inbox (the bell),
    then hands off to the push notifier — which is a no-op without FCM. The
    inbox write shares the caller's session/transaction, so an inbox entry
    exists exactly when the event it describes committed."""

    def __init__(self, session: AsyncSession, push: Notifier) -> None:
        self._repo = NotificationRepository(session)
        self._push = push

    async def notify_offer(self, rider_id: uuid.UUID, delivery: Delivery) -> None:
        await self._repo.add(
            Notification(
                user_id=rider_id,
                type="offer",
                title="New delivery request",
                body=f"Pickup near {delivery.pickup_address}"[:255],
                delivery_id=delivery.id,
            )
        )
        await self._push.notify_offer(rider_id, delivery)

    async def notify_status(self, delivery: Delivery) -> None:
        copy = _STATUS_COPY.get(delivery.status)
        if copy is not None:
            title, body = copy
            await self._repo.add(
                Notification(
                    user_id=delivery.sender_id,
                    type="status",
                    title=title,
                    body=body,
                    delivery_id=delivery.id,
                )
            )
        await self._push.notify_status(delivery)

    async def notify_order_status(
        self, customer_id: uuid.UUID, order: Order, *, title: str, body: str
    ) -> None:
        await self._repo.add(
            Notification(
                user_id=customer_id,
                type="order_status",
                title=title[:120],
                body=body[:255],
                order_id=order.id,
            )
        )
        await self._push.notify_order_status(
            customer_id, order, title=title, body=body
        )

    async def notify_milestone(
        self, user_id: uuid.UUID, *, title: str, body: str
    ) -> None:
        await self._repo.add(
            Notification(
                user_id=user_id,
                type="milestone",
                title=title[:120],
                body=body[:255],
            )
        )
        await self._push.notify_milestone(user_id, title=title, body=body)

    async def notify_document_expiring(
        self, user_id: uuid.UUID, *, title: str, body: str
    ) -> None:
        await self._repo.add(
            Notification(
                user_id=user_id,
                type="document_expiry",
                title=title[:120],
                body=body[:255],
            )
        )
        await self._push.notify_document_expiring(user_id, title=title, body=body)
