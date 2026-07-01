"""Pydantic schemas for payments."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.modules.enums import PaymentMethod, PaymentStatus


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    delivery_id: uuid.UUID
    method: PaymentMethod
    amount: float
    status: PaymentStatus
    provider_ref: str | None
    created_at: datetime
