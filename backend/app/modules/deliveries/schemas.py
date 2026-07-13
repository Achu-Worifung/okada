"""Pydantic schemas for the deliveries module."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.enums import (
    DeliveryStatus,
    PackageSize,
    PackageStatus,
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


class PackageCreate(BaseModel):
    """One item to carry on the trip — its own drop-off and recipient."""

    dropoff_address: str = Field(max_length=255)
    dropoff_lat: float
    dropoff_lng: float

    package_size: PackageSize
    package_description: str | None = None
    recipient_name: str = Field(max_length=120)
    recipient_phone: str = Field(max_length=20)


class PackageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sequence: int
    tracking_code: str

    dropoff_address: str
    dropoff_lat: float
    dropoff_lng: float

    package_size: PackageSize
    package_description: str | None
    recipient_name: str
    recipient_phone: str

    fare: float
    distance_km: float
    status: PackageStatus
    delivered_at: datetime | None

    # Live progress: number of other stops the rider must complete before this
    # package's drop-off. 0 = next stop. None = the trip hasn't picked up yet.
    stops_away: int | None = None


class PackageStatusUpdate(BaseModel):
    status: PackageStatus
    lat: float | None = None
    lng: float | None = None
    note: str | None = Field(default=None, max_length=255)


class DeliveryCreate(BaseModel):
    """Everything the client collects across the booking flow (screens 05–08).

    One pickup, one or more packages (each its own drop-off). The fare is
    computed server-side per leg, never trusted from the client.
    """

    pickup_address: str = Field(max_length=255)
    pickup_lat: float
    pickup_lng: float
    scheduled_at: datetime | None = None
    payment_method: PaymentMethod

    packages: list[PackageCreate] = Field(min_length=1, max_length=10)


class DeliveryStatusUpdate(BaseModel):
    status: DeliveryStatus
    lat: float | None = None
    lng: float | None = None
    note: str | None = Field(default=None, max_length=255)


class DeliveryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sender_id: uuid.UUID
    rider_id: uuid.UUID | None

    pickup_address: str
    pickup_lat: float
    pickup_lng: float
    scheduled_at: datetime | None

    status: DeliveryStatus
    base_fare: float
    distance_km: float
    distance_fee: float
    service_fee: float
    total_fare: float
    payment_method: PaymentMethod
    payment_status: PaymentStatus

    created_at: datetime
    packages: list[PackageRead] = []
    events: list[DeliveryEventRead] = []
