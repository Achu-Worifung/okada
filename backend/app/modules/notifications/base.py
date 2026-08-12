"""The notifier seam.

The delivery and dispatch services depend on this tiny ``Notifier`` protocol, not
on Firebase. In production it's a :class:`~app.modules.notifications.service.NotificationService`;
without FCM configured (and in tests) it's :class:`NullNotifier`. Notifications are
always best-effort — a push failure must never break a delivery transition.
"""
from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from app.modules.deliveries.models import Delivery
    from app.modules.orders.models import Order


class Notifier(Protocol):
    async def notify_offer(self, rider_id: uuid.UUID, delivery: Delivery) -> None: ...

    async def notify_status(self, delivery: Delivery) -> None: ...

    async def notify_order_status(
        self, customer_id: uuid.UUID, order: Order, *, title: str, body: str
    ) -> None: ...

    async def notify_milestone(
        self, user_id: uuid.UUID, *, title: str, body: str
    ) -> None: ...

    async def notify_document_expiring(
        self, user_id: uuid.UUID, *, title: str, body: str
    ) -> None: ...


class NullNotifier:
    """No-op notifier used when FCM is not configured."""

    async def notify_offer(self, rider_id: uuid.UUID, delivery: Delivery) -> None:
        return None

    async def notify_status(self, delivery: Delivery) -> None:
        return None

    async def notify_order_status(
        self, customer_id: uuid.UUID, order: Order, *, title: str, body: str
    ) -> None:
        return None

    async def notify_milestone(
        self, user_id: uuid.UUID, *, title: str, body: str
    ) -> None:
        return None

    async def notify_document_expiring(
        self, user_id: uuid.UUID, *, title: str, body: str
    ) -> None:
        return None
