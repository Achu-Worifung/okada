"""Schemas for platform settings."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class PlatformSettingsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    hourly_pay_enabled: bool
    hourly_rate: float


class PlatformSettingsUpdate(BaseModel):
    """Flip the launch hourly-pay incentive, or change its rate."""

    hourly_pay_enabled: bool | None = None
    hourly_rate: float | None = Field(default=None, ge=0)
