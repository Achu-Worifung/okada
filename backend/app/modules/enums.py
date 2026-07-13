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
    # PICKED_UP can jump straight to DELIVERED: on a single-package trip (or one
    # where every stop completes before the rider explicitly logs IN_TRANSIT)
    # the trip auto-completes as soon as its last package is delivered.
    DeliveryStatus.PICKED_UP: {
        DeliveryStatus.IN_TRANSIT,
        DeliveryStatus.DELIVERED,
        DeliveryStatus.CANCELLED,
    },
    DeliveryStatus.IN_TRANSIT: {DeliveryStatus.DELIVERED},
    DeliveryStatus.DELIVERED: set(),
    DeliveryStatus.CANCELLED: set(),
    DeliveryStatus.EXPIRED: set(),
}


class PackageStatus(StrEnum):
    """Lifecycle of one item within a multi-package delivery (a single trip/okada
    can carry several packages to several drop-offs, each tracked independently)."""

    PENDING = "pending"          # trip hasn't picked up yet
    IN_TRANSIT = "in_transit"    # rider has it, en route to its drop-off
    DELIVERED = "delivered"      # handed off at its drop-off


PACKAGE_TRANSITIONS: dict[PackageStatus, set[PackageStatus]] = {
    PackageStatus.PENDING: {PackageStatus.IN_TRANSIT},
    PackageStatus.IN_TRANSIT: {PackageStatus.DELIVERED},
    PackageStatus.DELIVERED: set(),
}


class PaymentMethod(StrEnum):
    CASH = "cash"
    PAYSTACK = "paystack"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
