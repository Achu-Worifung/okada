"""Schemas for platform settings."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class PlatformSettingsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    hourly_pay_enabled: bool
    hourly_rate: float
    # Read-only, from config: the cap a region falls back to when it has no
    # override of its own. Surfaced so the console can name the number instead
    # of telling an operator to "leave blank for the platform default" and
    # leaving them no way to learn what that default is.
    default_region_rider_cap: int = 0


class PlatformSettingsUpdate(BaseModel):
    """Flip the launch hourly-pay incentive, or change its rate."""

    hourly_pay_enabled: bool | None = None
    hourly_rate: float | None = Field(default=None, ge=0)
