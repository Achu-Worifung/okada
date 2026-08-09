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
    MomoProvider,
    PackageSize,
    PaymentMethod,
    PaymentStatus,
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
    new_users_today: int
    banned_users: int           # senders and riders currently suspended
    pending_verifications: int  # drivers whose documents are in, awaiting review
    action_needed_drivers: int  # drivers with at least one rejected document
    open_disputes: int          # rider disputes awaiting operator action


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
    expires_at: datetime | None = None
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

    # Moderation: an operator can ban a rider from working.
    is_banned: bool = False
    ban_reason: str | None = None
    banned_at: datetime | None = None

    # Waitlisted (not banned) by the dormant-rider sweep after going quiet — their
    # region spot was freed; they re-join a region to come back.
    waitlisted: bool = False
    waitlisted_at: datetime | None = None

    # Service region the rider works in.
    region_id: uuid.UUID | None = None

    completed_deliveries: int
    total_earned: float        # fare from delivered orders
    hourly_earned: float = 0.0  # wages from completed shifts (launch hourly pay)

    documents: list[AdminDriverDocument] = []


class AdminDriverPage(BaseModel):
    total: int
    items: list[AdminDriverRead]


class AdminUserRead(BaseModel):
    """A sender row in the user roster — who they are plus their lifetime
    behaviour, which is what an operator actually judges an account on."""

    user_id: uuid.UUID
    name: str | None
    phone: str
    avatar_initial: str | None
    joined_at: datetime

    is_banned: bool = False
    ban_reason: str | None = None
    banned_at: datetime | None = None

    # NULL means they have never accepted any version of the terms.
    terms_accepted_version: str | None = None

    total_orders: int
    completed_orders: int
    cancelled_orders: int
    active_orders: int          # accepted / picked_up / in_transit
    total_spend: float          # fares on delivered orders
    # Share of *finished* orders that ended cancelled, 0–1. Excludes orders still
    # in flight, which would otherwise drag a brand-new account's rate around.
    cancellation_rate: float
    last_order_at: datetime | None = None
    disputes_filed: int = 0


class AdminUserPage(BaseModel):
    total: int
    items: list[AdminUserRead]


class AdminUserOrder(BaseModel):
    """One of a user's recent orders, trimmed to what reads well in a list."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: DeliveryStatus
    pickup_address: str
    dropoff_address: str
    total_fare: float
    payment_method: PaymentMethod
    payment_status: PaymentStatus
    rider_name: str | None
    rating: int | None
    created_at: datetime


class AdminUserPaymentMethod(BaseModel):
    """A saved MoMo account. The phone is masked and the Paystack recipient code
    is never returned — an operator needs to see *that* a method exists and which
    one is default, not enough to move money with."""

    id: uuid.UUID
    provider: MomoProvider
    account_name: str
    masked_phone: str
    is_default: bool
    created_at: datetime


class AdminUserDevice(BaseModel):
    """A registered push device. The token is truncated to a fingerprint: enough
    to tell two devices apart, not enough to push to one."""

    platform: str
    token_hint: str
    created_at: datetime


class AdminUserDetail(AdminUserRead):
    """A user opened up: their recent orders and what's attached to the account."""

    recent_orders: list[AdminUserOrder] = []
    payment_methods: list[AdminUserPaymentMethod] = []
    devices: list[AdminUserDevice] = []


class DocumentReviewRequest(BaseModel):
    """Approve or reject one submitted driver document."""

    status: DocumentStatus
    note: str | None = None
    # Expiry read off the document, set at review time. Optional — omit for
    # documents that don't expire. Arms the renewal reminder job.
    expires_at: datetime | None = None


class BanRequest(BaseModel):
    """Ban an account. The reason is shown back in the console and kept on the
    user record. Shared by the driver and user rosters."""

    reason: str | None = Field(default=None, max_length=255)


class AdminModerationEvent(BaseModel):
    """One entry in an account's moderation history (ban / unban)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    action: str            # 'ban' | 'unban'
    reason: str | None
    actor: str             # fingerprint of the admin key that acted
    created_at: datetime


class AnnouncementCreate(BaseModel):
    """An operator-authored push/inbox broadcast."""

    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=255)
    target: AnnouncementTarget = AnnouncementTarget.ALL
    # Required only when ``target`` is ``region``.
    region_id: uuid.UUID | None = None
    # Minted per composed message by the client. Replaying it returns the
    # original send instead of fanning out again — the retry-safety valve for
    # an operator on a connection that drops mid-request.
    idempotency_key: str | None = Field(default=None, max_length=64)


class AnnouncementRead(BaseModel):
    """One past broadcast, for the log."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    body: str
    target: AnnouncementTarget
    region_id: uuid.UUID | None
    recipient_count: int
    created_at: datetime


class AnnouncementResult(AnnouncementRead):
    """The result of a send. ``replayed`` marks a response served from the
    idempotency log rather than a fresh fan-out, so the UI can say so."""

    replayed: bool = False


class AudienceSize(BaseModel):
    """How many people a target would reach — asked before sending."""

    recipients: int
