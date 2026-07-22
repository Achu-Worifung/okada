"""Pydantic schemas for payouts."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.enums import PayoutStatus


class PayoutCreate(BaseModel):
    amount: float = Field(gt=0)
    payment_method_id: uuid.UUID


class PayoutRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    amount: float
    status: PayoutStatus
    payment_method_id: uuid.UUID | None
    created_at: datetime
