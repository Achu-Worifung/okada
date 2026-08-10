"""The filing window — how long a sender has to report a problem.

One function, shared by the two places that must agree about it: the service
that rejects a late complaint, and the sender's delivery read that tells the app
when to stop offering the report flow. If they ever disagree, a sender is shown
a form the API then refuses — which is exactly the shape of bug worth spending a
module on.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.modules.deliveries.models import Delivery
from app.modules.enums import DeliveryStatus


def as_utc(value: datetime) -> datetime:
    """Treat a naive timestamp (SQLite round-trips lose tz) as UTC."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def dispute_deadline(delivery: Delivery, settings: Settings) -> datetime | None:
    """When this delivery stops being disputable, or None if it never does.

    None covers three cases that all mean "no deadline to show or enforce": the
    delivery hasn't completed, the window is switched off, or the row predates
    ``delivered_at`` and has no completion time to measure from. That last one
    keeps historical deliveries reportable rather than silently expiring them on
    a timestamp we never recorded.
    """
    hours = settings.dispute_window_hours
    if hours <= 0 or delivery.status is not DeliveryStatus.DELIVERED:
        return None
    if delivery.delivered_at is None:
        return None
    return as_utc(delivery.delivered_at) + timedelta(hours=hours)


def is_past_deadline(delivery: Delivery, settings: Settings) -> bool:
    deadline = dispute_deadline(delivery, settings)
    return deadline is not None and datetime.now(UTC) > deadline
