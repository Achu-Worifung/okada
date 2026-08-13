"""Pydantic schemas for the orders module."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.enums import OrderStatus, PaymentMethod, PaymentStatus


class OrderLineCreate(BaseModel):
    """One requested catalog item + quantity in a new order."""

    item_id: uuid.UUID
    # Which combination, for an item that comes in more than one. Omitted for a
    # flat item — and refused for an item that does have variants, because
    # "a shirt" is not something the store can hand anyone.
    variant_id: uuid.UUID | None = None
    quantity: int = Field(ge=1, le=99)


class OrderCreate(BaseModel):
    """Everything the customer collects at checkout. Prices are computed
    server-side from the catalog + route — never trusted from the client."""

    store_id: uuid.UUID
    items: list[OrderLineCreate] = Field(min_length=1, max_length=50)

    dropoff_address: str = Field(max_length=255)
    dropoff_lat: float
    dropoff_lng: float
    recipient_name: str = Field(max_length=120)
    recipient_phone: str = Field(max_length=20)
    note: str | None = Field(default=None, max_length=1000)

    payment_method: PaymentMethod
    # A saved Mobile Money account to debit directly (must belong to the
    # customer). None = the plain Paystack checkout flow.
    payment_method_id: uuid.UUID | None = None


class OrderQuoteRequest(BaseModel):
    """Ask for the delivery fare + total before committing to an order, so the
    checkout screen can show the customer what they'll pay."""

    store_id: uuid.UUID
    items: list[OrderLineCreate] = Field(min_length=1, max_length=50)
    dropoff_lat: float
    dropoff_lng: float


class OrderQuoteResponse(BaseModel):
    item_subtotal: float
    delivery_fare: float
    total: float
    distance_km: float


class OrderItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_item_id: uuid.UUID | None
    variant_id: uuid.UUID | None
    name: str
    option_values: dict[str, str]
    unit_price: float
    quantity: int
    line_total: float


class OrderEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: OrderStatus
    note: str | None
    created_at: datetime


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    store_id: uuid.UUID | None
    store_name: str
    # The live status, derived from the spawned delivery once one exists (see
    # OrderService). The stored column only ever advances to READY via the seller.
    status: OrderStatus

    item_subtotal: float
    delivery_fare: float
    total: float
    payment_method: PaymentMethod
    payment_status: PaymentStatus

    dropoff_address: str
    dropoff_lat: float
    dropoff_lng: float
    recipient_name: str
    recipient_phone: str
    note: str | None

    # The delivery carrying this order, once dispatched — the customer app tracks
    # it via the existing /track/{delivery_id} channel.
    delivery_id: uuid.UUID | None

    created_at: datetime
    items: list[OrderItemRead] = []
    events: list[OrderEventRead] = []
