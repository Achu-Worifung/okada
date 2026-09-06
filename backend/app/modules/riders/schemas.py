"""Pydantic schemas for the riders module (stub)."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.modules.enums import RiderPayMode


class RiderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    region_id: uuid.UUID | None
    is_online: bool
    vehicle: str | None
    current_lat: float | None
    current_lng: float | None
    # On the waitlist after a long spell offline — their region spot was freed
    # and they must re-join a region before going online again.
    waitlisted: bool = False


class RiderOnlineUpdate(BaseModel):
    is_online: bool
    current_lat: float | None = None
    current_lng: float | None = None


class RiderLocationUpdate(BaseModel):
    """A heartbeat published by an online rider every few seconds."""

    lat: float
    lng: float


class NearbyRiderRead(BaseModel):
    user_id: uuid.UUID
    lat: float
    lng: float
    distance_km: float
    eta_min: int


class RiderEarningsRead(BaseModel):
    """What a rider has earned — a statement, not a wallet.

    There is no balance, hold or withdrawal here any more. The fleet employs the
    rider and pays them; we only report what the work came to, and the fleet
    reconciles that against its own payroll (see the earnings export on the fleet
    console). Anything resembling custody of a rider's money was removed with
    ``modules/payouts``.
    """

    completed_deliveries: int
    total_earned: float
    # How the rider is currently paid, and the split of what they've earned.
    # ``delivery_earned`` is fare from completed deliveries; ``hourly_earned`` is
    # wages from completed shifts. ``total_earned`` is their sum.
    pay_mode: RiderPayMode = RiderPayMode.PER_DELIVERY
    delivery_earned: float = 0.0
    hourly_earned: float = 0.0


class RiderRegionUpdate(BaseModel):
    """A rider choosing (or changing) their service region."""

    region_id: uuid.UUID


class ShiftRead(BaseModel):
    """One clock-in → clock-out span for an hourly rider."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    started_at: datetime
    ended_at: datetime | None
    hourly_rate: float
    earnings: float
    # For an open shift: when it hits the fatigue cap and should auto–clock-out.
    # Null once closed (or when the cap is disabled).
    must_end_by: datetime | None = None

