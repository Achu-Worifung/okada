"""Schemas for the notifications module."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DeviceRegister(BaseModel):
    token: str = Field(min_length=1, max_length=255)
    platform: Literal["android", "ios", "web"]


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: str
    title: str
    body: str
    delivery_id: uuid.UUID | None
    order_id: uuid.UUID | None = None
    read: bool
    created_at: datetime


class InboxRead(BaseModel):
    """The bell's payload: latest notifications plus the badge count."""

    items: list[NotificationRead]
    unread: int
