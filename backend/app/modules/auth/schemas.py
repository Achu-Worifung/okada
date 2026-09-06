"""Pydantic schemas for authentication."""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.modules.users.schemas import UserRead

# Ghana E.164-ish phone format, e.g. +233241234567
_PHONE_PATTERN = r"^\+\d{8,15}$"


# The fleet code a rider is given when their fleet onboards them — the tenant's
# slug, delivered by the link or QR the fleet sends. Same character set as the
# slug column so a typo fails validation rather than a lookup.
_FLEET_PATTERN = r"^[a-z0-9][a-z0-9-]{0,62}$"


class OtpRequest(BaseModel):
    phone: str = Field(pattern=_PHONE_PATTERN, examples=["+233241234567"])
    fleet: str | None = Field(
        default=None, pattern=_FLEET_PATTERN, examples=["acme-couriers"]
    )


class OtpVerify(BaseModel):
    phone: str = Field(pattern=_PHONE_PATTERN, examples=["+233241234567"])
    code: str = Field(min_length=4, max_length=8, examples=["000000"])
    fleet: str | None = Field(
        default=None, pattern=_FLEET_PATTERN, examples=["acme-couriers"]
    )


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead
