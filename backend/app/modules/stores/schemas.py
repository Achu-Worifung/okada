"""Pydantic schemas for stores and catalog items."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class StoreUpdate(BaseModel):
    """Seller edits to their store profile. All fields optional — only the ones
    supplied are changed (a partial update)."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    address: str | None = Field(default=None, max_length=255)
    lat: float | None = None
    lng: float | None = None
    region_id: uuid.UUID | None = None
    is_open: bool | None = None


class StoreItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    price: float = Field(ge=0)
    photo_path: str | None = Field(default=None, max_length=255)
    is_available: bool = True


class StoreItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    price: float | None = Field(default=None, ge=0)
    photo_path: str | None = Field(default=None, max_length=255)
    is_available: bool | None = None


class StoreItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    name: str
    description: str | None
    price: float
    photo_path: str | None
    is_available: bool
    created_at: datetime


class StoreRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    seller_id: uuid.UUID
    name: str
    description: str | None
    logo_path: str | None
    address: str | None
    lat: float | None
    lng: float | None
    region_id: uuid.UUID | None
    is_open: bool
    is_deliverable: bool
    created_at: datetime


class StoreWithItemsRead(StoreRead):
    """A store plus its catalog — the customer store-detail payload."""

    items: list[StoreItemRead] = []
