"""Pydantic schemas for the users module."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.enums import UserRole


class OnboardingRead(BaseModel):
    """First-run walkthrough state, so the app shows each coach mark once."""

    model_config = ConfigDict(from_attributes=True)

    sender_walkthrough_seen: bool
    rider_cashout_walkthrough_seen: bool
    rider_first_ride_celebrated: bool


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    phone: str
    name: str | None
    role: UserRole
    avatar_initial: str | None
    created_at: datetime

    # Onboarding / walkthrough flags — carried on the profile so the client can
    # decide what to show without a second round-trip.
    sender_walkthrough_seen: bool = False
    rider_cashout_walkthrough_seen: bool = False
    rider_first_ride_celebrated: bool = False

    # Terms acceptance — the client compares this against the version it ships
    # and gates sign-up on the consent screen when they differ.
    terms_accepted_version: str | None = None
    terms_accepted_at: datetime | None = None

    # Ban state — surfaced so a banned rider is told why they can't go online,
    # instead of being left at a silent 403.
    is_banned: bool = False
    ban_reason: str | None = None


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    role: UserRole | None = None


class TermsAcceptance(BaseModel):
    """The user accepting a specific version of the Terms of Service."""

    version: str = Field(min_length=1, max_length=32)
