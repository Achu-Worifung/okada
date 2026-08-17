"""Schemas for the pre-launch waitlist."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.enums import StoreCategory, WaitlistRole

# Same shape check the portals use — enough to catch a typo, not an attempt to
# validate deliverability. See app/modules/developers/schemas.py.
_EMAIL = re.compile(r"^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$")

# Ghanaian mobile numbers, as people actually type them: 0244123456,
# 233244123456, +233 24 412 3456. Spaces, dashes and brackets are stripped
# before this runs, so the pattern only has to cope with the two prefixes.
_PHONE = re.compile(r"^(?:\+?233|0)\d{9}$")


class WaitlistJoin(BaseModel):
    """One "Reserve your spot" submission from the marketing site."""

    role: WaitlistRole
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: str = Field(max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    source: str | None = Field(default=None, max_length=40)
    # The area they'll be active in. Optional and free text — this is a
    # pre-launch planning signal, not an address we route against.
    location: str | None = Field(default=None, max_length=120)
    # What a seller intends to stock. Only meaningful for the seller role; the
    # model validator below drops anything a buyer or rider sends, so the field
    # can never carry a contradiction into the database.
    categories: list[StoreCategory] = Field(default_factory=list)

    @field_validator("first_name", "last_name", "source", "location")
    @classmethod
    def _trim(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @model_validator(mode="after")
    def _categories_are_a_sellers_choice(self) -> "WaitlistJoin":
        """Keep categories with the one role they mean something for.

        A buyer or rider has nothing to stock, so a category on their signup is
        noise at best and a lie the browse filters would trust at worst. Drop
        it rather than reject: the marketing form may leave a stale selection in
        the payload when someone switches role, and that is not the visitor's
        mistake to be shown an error for. For a seller, de-duplicate while
        preserving the order they were picked in.
        """
        if self.role is not WaitlistRole.SELLER:
            self.categories = []
        else:
            self.categories = list(dict.fromkeys(self.categories))
        return self

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not _EMAIL.match(value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("phone")
    @classmethod
    def _check_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        # Formatting is the sender's business, not ours: strip it and keep the
        # digits, so one number is stored one way however it was typed.
        value = re.sub(r"[\s\-()]", "", value)
        if not value:
            return None
        if not _PHONE.match(value):
            raise ValueError("Enter a Ghanaian mobile number, e.g. 024 412 3456.")
        return value


class WaitlistJoinRead(BaseModel):
    """The confirmation the site shows after a successful reservation.

    ``status`` distinguishes a fresh signup from someone who was already on the
    list, so the page can say "you're already in" rather than pretending to add
    them again. Both are successes — a repeat submission is never an error.
    """

    status: Literal["joined", "already_on_list"]
    role: WaitlistRole
    position: int
