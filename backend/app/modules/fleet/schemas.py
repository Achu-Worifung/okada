"""Pydantic schemas for the developer portal."""
from __future__ import annotations

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, computed_field, field_validator

# Deliberately permissive: this is a shape check, not an address validator. The
# only address that matters is one the developer can actually read, and nothing
# here is sent by mail — so a regex beats pulling in `email-validator`.
_EMAIL = re.compile(r"^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$")

MIN_PASSWORD_LENGTH = 10


def normalise_email(value: str) -> str:
    """Trim and lower-case, so ``Ama@Shop.GH`` and ``ama@shop.gh`` are one account."""
    return value.strip().lower()


class DeveloperRegisterRequest(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=200)
    company: str = Field(min_length=1, max_length=120)

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str) -> str:
        value = normalise_email(value)
        if not _EMAIL.match(value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("company")
    @classmethod
    def _trim_company(cls, value: str) -> str:
        return value.strip()


class DeveloperLoginRequest(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=200)

    @field_validator("email")
    @classmethod
    def _normalise(cls, value: str) -> str:
        return normalise_email(value)


class DeveloperRead(BaseModel):
    """The signed-in account. Never carries the password hash."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    company: str
    created_at: datetime
    last_login_at: datetime | None
    email_verified_at: datetime | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def email_verified(self) -> bool:
        """The flag the dashboard actually branches on.

        Derived rather than stored so there is one source of truth, and exposed
        as a boolean because "when" is an audit detail the console has no use
        for — it only ever asks *whether*.
        """
        return self.email_verified_at is not None


class DeveloperAuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    developer: DeveloperRead


class DeveloperKeyCreateRequest(BaseModel):
    """A developer mints a key for one of their environments or integrations."""

    label: str = Field(min_length=1, max_length=120)
    webhook_url: HttpUrl | None = None

    @field_validator("label")
    @classmethod
    def _trim_label(cls, value: str) -> str:
        return value.strip()
