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


class FleetRegisterRequest(BaseModel):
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


class FleetLoginRequest(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=200)

    @field_validator("email")
    @classmethod
    def _normalise(cls, value: str) -> str:
        return normalise_email(value)


class FleetUserRead(BaseModel):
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


class FleetAuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: FleetUserRead


class FleetKeyCreateRequest(BaseModel):
    """A developer mints a key for one of their environments or integrations."""

    label: str = Field(min_length=1, max_length=120)
    webhook_url: HttpUrl | None = None

    @field_validator("label")
    @classmethod
    def _trim_label(cls, value: str) -> str:
        return value.strip()


class FleetBrandingRead(BaseModel):
    """What a fleet's customers and staff see instead of ours."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    slug: str
    app_display_name: str | None = None
    logo_url: str | None = None
    primary_color: str | None = None
    support_phone: str | None = None


class FleetBrandingUpdate(BaseModel):
    """Every field optional — omitted ones are left alone."""

    app_display_name: str | None = Field(default=None, max_length=60)
    logo_url: str | None = Field(default=None, max_length=500)
    # A hex colour. Validated here rather than trusted, because it is
    # interpolated into a stylesheet the console serves: a value that is not a
    # colour is a value that can close a CSS declaration and open something else.
    primary_color: str | None = Field(
        default=None, pattern=r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$"
    )
    support_phone: str | None = Field(default=None, max_length=32)


class PublicBrandingRead(BaseModel):
    """Branding for a page that has no session yet.

    The console's sign-in screen and the public tracking page both need to wear
    a fleet's colours before anyone has authenticated. Deliberately thin: a
    display name, a logo, a colour, a support number — nothing about the
    fleet's operations, staff or customers, because this is readable by anyone
    who can guess a slug.
    """

    model_config = ConfigDict(from_attributes=True)

    slug: str
    display_name: str
    logo_url: str | None = None
    primary_color: str | None = None
    support_phone: str | None = None
