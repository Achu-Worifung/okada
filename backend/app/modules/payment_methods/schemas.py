"""Pydantic schemas for saved payment methods."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.enums import MomoProvider


class PaymentMethodCreate(BaseModel):
    provider: MomoProvider
    phone: str = Field(min_length=9, max_length=20)
    account_name: str = Field(min_length=1, max_length=120)
    is_default: bool = False


class PaymentMethodRead(BaseModel):
    # paystack_recipient_code is intentionally not exposed — provider-internal.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider: MomoProvider
    phone: str
    account_name: str
    is_default: bool
    created_at: datetime
