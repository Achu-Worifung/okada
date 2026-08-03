"""Pydantic schemas for the regions module."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class RegionRead(BaseModel):
    """A service area as shown to a rider picking one at signup."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    is_active: bool
    # The effective cap and how full it is, so the signup UI can grey out a
    # region that's already full instead of failing the rider at submit time.
    rider_cap: int
    rider_count: int
    accepting_riders: bool


class RegionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=1, max_length=60, pattern=r"^[a-z0-9-]+$")
    rider_cap: int | None = Field(default=None, ge=0)
    is_active: bool = True


class RegionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    rider_cap: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class RegionAssign(BaseModel):
    """A rider choosing (or changing) their service region."""

    region_id: uuid.UUID


class AdminRegionRead(RegionRead):
    """Region row for the admin console — adds the raw override + timestamps."""

    rider_cap_override: int | None
    created_at: datetime
