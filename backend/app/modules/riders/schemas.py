"""Pydantic schemas for the riders module (stub)."""
from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict


class RiderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    is_online: bool
    vehicle: str | None
    current_lat: float | None
    current_lng: float | None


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
    completed_deliveries: int
    total_earned: float
    total_withdrawn: float = 0.0
    available_balance: float = 0.0
