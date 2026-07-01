"""Pydantic schemas for authentication."""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.modules.users.schemas import UserRead

# Ghana E.164-ish phone format, e.g. +233241234567
_PHONE_PATTERN = r"^\+\d{8,15}$"


class OtpRequest(BaseModel):
    phone: str = Field(pattern=_PHONE_PATTERN, examples=["+233241234567"])


class OtpVerify(BaseModel):
    phone: str = Field(pattern=_PHONE_PATTERN, examples=["+233241234567"])
    code: str = Field(min_length=4, max_length=8, examples=["000000"])


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead
