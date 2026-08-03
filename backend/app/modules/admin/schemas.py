"""Response schemas for the admin console.

These mirror the underlying aggregates but flatten in the human-readable bits an
operator needs at a glance — the sender's and rider's names on an order, a
driver's derived verification state — that the owner-scoped APIs never join in.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.enums import (
    DeliveryStatus,
    DocumentStatus,
    DocumentType,
    PackageSize,
    PaymentMethod,
    PaymentStatus,
    RiderPayMode,
    VerificationStatus,
)
from app.modules.notifications.announcements import AnnouncementTarget


class AdminOverview(BaseModel):
    """Headline metrics for the dashboard landing view."""

    # Deliveries
    total_deliveries: int
    pending_deliveries: int
    active_deliveries: int      # accepted / picked_up / in_transit
    delivered_deliveries: int
    cancelled_deliveries: int
    expired_deliveries: int
    deliveries_today: int
    # Full status → count map (drives the breakdown bar; superset of the above).
    status_breakdown: dict[str, int]

    # Money (GH₵)
    revenue_total: float        # sum of fares on delivered orders
    revenue_today: float
    average_fare: float         # over delivered orders

    # People
    total_users: int
    total_senders: int
    total_riders: int
    online_riders: int
    pending_verifications: int  # drivers whose documents are in, awaiting review
    action_needed_drivers: int  # drivers with at least one rejected document


class AdminDeliveryRead(BaseModel):
    """One order in the live-orders table — the delivery plus who's on each end."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: DeliveryStatus
    order_group_id: uuid.UUID | None

    pickup_address: str
    pickup_lat: float
    pickup_lng: float
    dropoff_address: str
    dropoff_lat: float
    dropoff_lng: float
    stop_count: int

    package_size: PackageSize
    recipient_name: str
    recipient_phone: str
    scheduled_at: datetime | None

    total_fare: float
    payment_method: PaymentMethod
    payment_status: PaymentStatus
    rating: int | None

    sender_id: uuid.UUID
    sender_name: str | None
    sender_phone: str | None
    rider_id: uuid.UUID | None
    rider_name: str | None
    rider_phone: str | None

    created_at: datetime


class AdminDeliveryEvent(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: DeliveryStatus
    lat: float | None
    lng: float | None
    note: str | None
    created_at: datetime


class AdminDeliveryDetail(AdminDeliveryRead):
    """A single order opened up: fare breakdown and its status timeline."""

    base_fare: float
    distance_km: float
    distance_fee: float
    service_fee: float
    package_description: str | None
    events: list[AdminDeliveryEvent] = []


class AdminDeliveryPage(BaseModel):
    """A page of orders, with the unfiltered total so the UI can paginate."""

    total: int
    items: list[AdminDeliveryRead]


class AdminDriverDocument(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: DocumentType
    status: DocumentStatus
    note: str | None
    created_at: datetime
    updated_at: datetime


class AdminDriverRead(BaseModel):
    """A driver row in the onboarding/roster view."""

    user_id: uuid.UUID
    name: str | None
    phone: str
    avatar_initial: str | None
    joined_at: datetime

    is_online: bool
    vehicle: str | None
    verification_status: VerificationStatus

    # Service region + how the rider is paid (launch hourly vs. per-delivery).
    region_id: uuid.UUID | None = None
    pay_mode: RiderPayMode = RiderPayMode.PER_DELIVERY
    hourly_rate: float | None = None

    completed_deliveries: int
    total_earned: float        # fare from delivered orders
    hourly_earned: float = 0.0  # wages from completed shifts

    documents: list[AdminDriverDocument] = []


class AdminDriverPage(BaseModel):
    total: int
    items: list[AdminDriverRead]


class DocumentReviewRequest(BaseModel):
    """Approve or reject one submitted driver document."""

    status: DocumentStatus
    note: str | None = None


class DriverPayUpdate(BaseModel):
    """Switch a rider between hourly (launch) and per-delivery pay."""

    pay_mode: RiderPayMode
    # Per-rider hourly rate override (GH₵/hour); null falls back to the launch
    # default. Ignored while the rider is on per-delivery pay.
    hourly_rate: float | None = Field(default=None, ge=0)


class AnnouncementCreate(BaseModel):
    """An operator-authored push/inbox broadcast."""

    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=255)
    target: AnnouncementTarget = AnnouncementTarget.ALL
    # Required only when ``target`` is ``region``.
    region_id: uuid.UUID | None = None


class AnnouncementResult(BaseModel):
    recipients: int
