"""Pydantic schemas for the seller dashboard portal."""
from __future__ import annotations

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

# Deliberately permissive shape check (see the developer portal for the rationale).
_EMAIL = re.compile(r"^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$")

MIN_PASSWORD_LENGTH = 10


def normalise_email(value: str) -> str:
    """Trim and lower-case, so ``Ama@Shop.GH`` and ``ama@shop.gh`` are one account."""
    return value.strip().lower()


class SellerRegisterRequest(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=200)
    # The store's name — captured at signup so a brand-new seller lands on a
    # dashboard with a store already created, ready to add items to.
    store_name: str = Field(min_length=1, max_length=120)

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str) -> str:
        value = normalise_email(value)
        if not _EMAIL.match(value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("store_name")
    @classmethod
    def _trim_name(cls, value: str) -> str:
        return value.strip()


class SellerLoginRequest(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=200)

    @field_validator("email")
    @classmethod
    def _normalise(cls, value: str) -> str:
        return normalise_email(value)


class SellerProfileUpdate(BaseModel):
    """A seller's edits to their own account. All fields optional."""

    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=20)

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = normalise_email(value)
        if not _EMAIL.match(value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("phone")
    @classmethod
    def _trim_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=200)


class SellerRead(BaseModel):
    """The signed-in seller. Never carries the password hash."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    phone: str | None = None
    created_at: datetime
    last_login_at: datetime | None
    email_verified_at: datetime | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def email_verified(self) -> bool:
        """Whether this seller may open the store. See DeveloperRead for why
        this is derived rather than stored."""
        return self.email_verified_at is not None


class SellerAuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    seller: SellerRead
