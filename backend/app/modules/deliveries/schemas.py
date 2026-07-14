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
)


class DeliveryEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: DeliveryStatus
    lat: float | None
    lng: float | None
    note: str | None
    created_at: datetime


class DeliveryCreate(BaseModel):
    """Everything the client collects across the booking flow (screens 05–08).

    The fare is computed server-side from the route, never trusted from the client.
    """

    pickup_address: str = Field(max_length=255)
    pickup_lat: float
    pickup_lng: float
    dropoff_address: str = Field(max_length=255)
    dropoff_lat: float
    dropoff_lng: float

    package_size: PackageSize
    package_description: str | None = None
    recipient_name: str = Field(max_length=120)
    recipient_phone: str = Field(max_length=20)
    scheduled_at: datetime | None = None

    payment_method: PaymentMethod


class DeliveryStatusUpdate(BaseModel):
    status: DeliveryStatus
    lat: float | None = None
    lng: float | None = None
    note: str | None = Field(default=None, max_length=255)


class DeliveryRatingCreate(BaseModel):
    """The sender's post-delivery star rating of the rider."""

    rating: int = Field(ge=1, le=5)
    note: str | None = Field(default=None, max_length=255)


class DeliveryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sender_id: uuid.UUID
    rider_id: uuid.UUID | None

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
    events: list[DeliveryEventRead] = []
