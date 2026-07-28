"""Domain enumerations shared across the delivery aggregate.

Kept in one place so the API schemas, ORM models and Flutter client stay in
agreement on the canonical string values.
"""
from __future__ import annotations

from enum import StrEnum


class UserRole(StrEnum):
    SENDER = "sender"
    RIDER = "rider"


class PackageSize(StrEnum):
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


class DeliveryStatus(StrEnum):
    """Lifecycle of a delivery from request to completion."""

    PENDING = "pending"        # created, finding a rider
    ACCEPTED = "accepted"      # a rider is on the way to pickup
    PICKED_UP = "picked_up"    # rider has the package
    IN_TRANSIT = "in_transit"  # heading to drop-off
    DELIVERED = "delivered"    # completed
    CANCELLED = "cancelled"
    EXPIRED = "expired"        # no rider could be found before the deadline


# Allowed forward transitions — the single source of truth for lifecycle rules.
DELIVERY_TRANSITIONS: dict[DeliveryStatus, set[DeliveryStatus]] = {
    DeliveryStatus.PENDING: {
        DeliveryStatus.ACCEPTED,
        DeliveryStatus.CANCELLED,
        DeliveryStatus.EXPIRED,
    },
    DeliveryStatus.ACCEPTED: {DeliveryStatus.PICKED_UP, DeliveryStatus.CANCELLED},
    DeliveryStatus.PICKED_UP: {DeliveryStatus.IN_TRANSIT, DeliveryStatus.CANCELLED},
    DeliveryStatus.IN_TRANSIT: {DeliveryStatus.DELIVERED},
    DeliveryStatus.DELIVERED: set(),
    DeliveryStatus.CANCELLED: set(),
    DeliveryStatus.EXPIRED: set(),
}


class StopStatus(StrEnum):
    """State of a single drop-off within a multi-stop delivery."""

    PENDING = "pending"
    DELIVERED = "delivered"


class PaymentMethod(StrEnum):
    CASH = "cash"
    PAYSTACK = "paystack"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"


class MomoProvider(StrEnum):
    """Ghanaian Mobile Money networks a payment method can belong to."""

    MTN = "mtn"
    VODAFONE = "vodafone"
    AIRTELTIGO = "airteltigo"


class PayoutStatus(StrEnum):
    """Lifecycle of a rider withdrawal."""

    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"


class VerificationMethod(StrEnum):
    """How a delivery's handover is confirmed, chosen by the sender at booking."""

    NONE = "none"      # rider marks delivered, no proof (default)
    OTP = "otp"        # recipient is texted a code; rider enters it to complete
    PHOTO = "photo"    # rider uploads a proof-of-delivery photo to complete


class DocumentType(StrEnum):
    """The documents a rider must submit to get verified."""

    GHANA_CARD = "ghana_card"
    LICENSE = "license"
    INSURANCE = "insurance"
    SELFIE = "selfie"


class DocumentStatus(StrEnum):
    """Review state of one submitted rider document."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class VerificationStatus(StrEnum):
    """Overall rider verification state, derived from the documents."""

    INCOMPLETE = "incomplete"       # not all documents uploaded yet
    PENDING = "pending"             # everything in, awaiting review
    ACTION_NEEDED = "action_needed"  # at least one document rejected
    APPROVED = "approved"
