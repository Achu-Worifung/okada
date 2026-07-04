"""Schemas for the notifications module."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class DeviceRegister(BaseModel):
    token: str = Field(min_length=1, max_length=255)
    platform: Literal["android", "ios", "web"]
