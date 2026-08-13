"""Schemas for the admin console's seller/store management."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel

from app.modules.enums import StoreCategory


class AdminSellerRow(BaseModel):
    """One seller in the admin roster — enough to scan and act on."""

    id: uuid.UUID
    email: str
    phone: str | None
    is_suspended: bool
    store_id: uuid.UUID | None
    store_name: str | None
    category: StoreCategory | None
    is_open: bool
    store_suspended: bool
    rating_avg: float
    rating_count: int
    created_at: datetime
    last_login_at: datetime | None


class AdminSellerPage(BaseModel):
    total: int
    items: list[AdminSellerRow]


class AdminSellerOrder(BaseModel):
    id: uuid.UUID
    status: str
    total: float
    created_at: datetime


class AdminSellerDetail(AdminSellerRow):
    """A seller with their store's catalog size and most recent orders."""

    description: str | None
    address: str | None
    item_count: int
    recent_orders: list[AdminSellerOrder]


class AdminEmailChange(BaseModel):
    email: str
