"""Schemas for the public (unauthenticated) package-tracking view.

The mobile app tracks a delivery over an authenticated WebSocket, and the
sender's own REST endpoints return the full record. This view is different: it
is what someone holding only a **tracking reference** may see — a recipient the
sender shared the link with, or the sender following along from a browser. It
therefore carries the delivery's *progress* and route, but never its private
data: no phone numbers, no fare, no verification code, and personal names are
reduced to a first name plus an initial.
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.modules.enums import DeliveryStatus, PackageSize, StopStatus
from app.modules.fleet.schemas import PublicBrandingRead


class PublicTrackingEvent(BaseModel):
    """One entry on the public timeline — a status change and when it happened.

    Coordinates ride along so a map can plot the journey; they are the same
    coarse pickup/drop-off/rider points the app already shows, nothing finer."""

    status: DeliveryStatus
    note: str | None
    lat: float | None
    lng: float | None
    created_at: datetime


class PublicTrackingStop(BaseModel):
    """A single drop in a multi-drop trip, redacted to its progress."""

    sequence: int
    dropoff_address: str
    # The address is already public here, so its coordinate reveals nothing
    # further — and without it a browser map could only draw a straight line
    # from the pickup to the last drop, skipping the stops in between.
    dropoff_lat: float
    dropoff_lng: float
    recipient_name: str
    status: StopStatus
    delivered_at: datetime | None
    # Minutes until the rider reaches *this* drop, cumulative along the visiting
    # order from the rider's current position — so an earlier stop reads sooner
    # than a later one. Null when the trip isn't live, or this drop is done.
    eta_min: int | None = None


class PublicRider(BaseModel):
    """The rider carrying the package, once one is assigned. Enough to recognise
    the person at the door — a first name, the bike, a rating — and nothing that
    would let a stranger contact or locate them off-trip.

    ``lat``/``lng`` are the rider's live position, the same fix the mobile app's
    tracking socket has always carried, so a browser can plot the same dot. They
    are present only while this delivery is in flight and the rider's heartbeat
    is current: null before pickup dispatch, after the drop, and whenever the
    rider's app has stopped reporting."""

    name: str | None
    vehicle: str | None
    rating: float | None
    lat: float | None = None
    lng: float | None = None


class PublicTrackingRead(BaseModel):
    """The whole public tracking view for one delivery reference."""

    reference: str
    status: DeliveryStatus
    package_size: PackageSize

    pickup_address: str
    pickup_lat: float
    pickup_lng: float
    dropoff_address: str
    dropoff_lat: float
    dropoff_lng: float

    recipient_name: str
    scheduled_at: datetime | None
    created_at: datetime

    # Minutes until the rider reaches the final drop (this delivery's own
    # recipient), at the end of the visiting order. Null when the trip isn't
    # live. For a single-drop delivery this is simply the arrival estimate.
    eta_min: int | None = None

    rider: PublicRider | None
    events: list[PublicTrackingEvent]
    stops: list[PublicTrackingStop]

    # Whose delivery this is, so the page can wear their colours.
    #
    # Carried on the response rather than fetched separately because the route
    # has already had to resolve the fleet to read the delivery at all — the
    # tenant is bound by the time this is built, so it costs one primary-key
    # read and no round trip. It also means a link on the old single-domain URL
    # is branded too, which matters: a tracking SMS is read days after it is
    # sent, and there are links in people's phones right now.
    #
    # ``PublicBrandingRead`` rather than a shape of its own — it is the same
    # question the console's sign-in page asks, and two answers to one question
    # drift.
    fleet: PublicBrandingRead | None = None
