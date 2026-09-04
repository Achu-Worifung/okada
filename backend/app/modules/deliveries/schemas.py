"""Pydantic schemas for the deliveries module."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.enums import (
    DeliveryStatus,
    PackageSize,
    PaymentMethod,
    PaymentStatus,
    StopStatus,
    VerificationMethod,
)


class DeliveryEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: DeliveryStatus
    lat: float | None
    lng: float | None
    note: str | None
    created_at: datetime


# A delivery is a real rider going to a real address with a package for a real
# person, so the strings that say who and where are required to *say* something.
# ``max_length`` alone let an empty one through on every booking path — app,
# Partner API and console alike — and an empty recipient name is a rider at a
# door with a parcel for nobody.
_ADDRESS = Field(min_length=1, max_length=255)
_NAME = Field(min_length=1, max_length=120)
_PHONE = Field(min_length=1, max_length=20)


class DeliveryStopCreate(BaseModel):
    """An earlier drop-off (waypoint) in a multi-stop delivery — visited before
    the delivery's final destination, in the order supplied."""

    dropoff_address: str = _ADDRESS
    dropoff_lat: float
    dropoff_lng: float
    recipient_name: str = _NAME
    recipient_phone: str = _PHONE
    package_size: PackageSize
    package_description: str | None = None


class DeliveryStopRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sequence: int
    dropoff_address: str
    dropoff_lat: float
    dropoff_lng: float
    recipient_name: str
    recipient_phone: str
    package_size: PackageSize
    package_description: str | None
    status: StopStatus
    delivered_at: datetime | None
    # Whether this waypoint's proof photo is uploaded (photo verification). The
    # per-stop OTP code is never exposed — only its recipient is told it.
    proof_uploaded: bool


class StopComplete(BaseModel):
    """Body for completing a waypoint — the recipient's handover code, when the
    delivery uses OTP verification."""

    code: str | None = Field(default=None, max_length=8)


class DeliveryCreate(BaseModel):
    """Everything the client collects across the booking flow (screens 05–08).

    The fare is computed server-side from the route, never trusted from the client.
    """

    pickup_address: str = _ADDRESS
    pickup_lat: float
    pickup_lng: float
    dropoff_address: str = _ADDRESS
    dropoff_lat: float
    dropoff_lng: float

    package_size: PackageSize
    package_description: str | None = None
    recipient_name: str = _NAME
    recipient_phone: str = _PHONE
    scheduled_at: datetime | None = None

    # How the handover is confirmed. Defaults to no verification.
    verification_method: VerificationMethod = VerificationMethod.NONE

    payment_method: PaymentMethod
    # A saved Mobile Money account to debit directly (must belong to the
    # sender). None = the plain Paystack checkout flow.
    payment_method_id: uuid.UUID | None = None

    # The signed quote token the customer was shown (from POST /pricing/quote*).
    # When present, the delivery is charged the fare locked into it rather than
    # re-priced, so the quoted number holds even if the rate card changed since —
    # provided the token is still valid and the route matches. None re-prices at
    # the current rate card (the quote-less path).
    quote_token: str | None = None

    # Optional earlier drop-offs, visited in order before the final destination
    # above. Empty = an ordinary single-drop delivery (unchanged behaviour).
    additional_stops: list[DeliveryStopCreate] = Field(
        default_factory=list, max_length=10
    )


class DeliveryStatusUpdate(BaseModel):
    status: DeliveryStatus
    lat: float | None = None
    lng: float | None = None
    note: str | None = Field(default=None, max_length=255)
    # The handover code the rider collected from the recipient, required to
    # complete an OTP-verified delivery.
    code: str | None = Field(default=None, max_length=8)


class DeliveryRatingCreate(BaseModel):
    """The sender's post-delivery star rating of the rider."""

    rating: int = Field(ge=1, le=5)
    note: str | None = Field(default=None, max_length=255)


class DeliveryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sender_id: uuid.UUID
    rider_id: uuid.UUID | None
    # Set when this delivery is one of several split from a single multi-drop
    # booking (drops that diverged in direction); null otherwise.
    order_group_id: uuid.UUID | None = None

    pickup_address: str
    pickup_lat: float
    pickup_lng: float
    dropoff_address: str
    dropoff_lat: float
    dropoff_lng: float

    package_size: PackageSize
    package_description: str | None
    recipient_name: str
    recipient_phone: str
    scheduled_at: datetime | None

    # Proof-of-delivery method + whether a proof photo has been uploaded. The
    # OTP code itself is never exposed (only the recipient is told it).
    verification_method: VerificationMethod
    proof_uploaded: bool

    status: DeliveryStatus
    base_fare: float
    distance_km: float
    distance_fee: float
    service_fee: float
    total_fare: float
    payment_method: PaymentMethod
    payment_status: PaymentStatus

    rating: int | None
    rating_note: str | None

    created_at: datetime
    # When the rider completed it, and the deadline for the sender to report a
    # problem with it. ``disputable_until`` is populated only on the sender's
    # own delivery reads — it is derived from the operator-tunable filing
    # window, not stored, and null means there is no deadline (either the
    # delivery hasn't completed, or the window is switched off). The app uses it
    # so a sender isn't offered a report flow that will refuse their submission
    # after they've typed it out.
    delivered_at: datetime | None = None
    disputable_until: datetime | None = None
    events: list[DeliveryEventRead] = []
    # Earlier drop-offs (waypoints); empty for a single-drop delivery. The final
    # destination is the dropoff_*/recipient_* fields above.
    stops: list[DeliveryStopRead] = []


class OrderRead(BaseModel):
    """The result of booking a multi-drop order: one delivery when the drops
    share a direction, or several (one rider each) when they diverge."""

    order_group_id: uuid.UUID | None
    split: bool
    deliveries: list[DeliveryRead]
