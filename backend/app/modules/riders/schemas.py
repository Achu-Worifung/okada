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
