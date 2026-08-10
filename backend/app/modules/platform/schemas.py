"""Schemas for platform settings.

Every bound here is enforced server-side. The console validates too, for a
better error message, but these are what actually stop a bad value: an operator
typing into a browser is one client of the API, not the only one.
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _normalise_country(value: str | None) -> str:
    """An ISO 3166-1 alpha-2 code, or "" for worldwide search."""
    code = (value or "").strip().lower()
    if code and (len(code) != 2 or not code.isalpha()):
        raise ValueError(
            "Use a two-letter country code (e.g. gh), or leave it empty to "
            "search worldwide."
        )
    return code


class PlatformSettingsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    # Launch incentive
    hourly_pay_enabled: bool
    hourly_rate: float

    # Maps / location search
    maps_live: bool
    maps_country_code: str
    maps_bias_lat: float | None
    maps_bias_lng: float | None

    # Pricing
    pricing_base_fare: float
    pricing_per_km: float
    pricing_service_fee: float
    pricing_min_fare: float
    pricing_quote_ttl_seconds: int

    # Delivery constraints
    max_delivery_distance_km: float

    # Riders
    max_shift_hours: float
    default_region_rider_cap: int
    inactive_rider_max_days: int

    # Dispute escrow
    payout_clearing_hours: int
    dispute_window_hours: int

    # Dispatch
    dispatch_offer_timeout_s: int
    dispatch_offer_grace_s: int
    dispatch_radius_km: float
    dispatch_radius_max_km: float
    dispatch_radius_step_km: float
    dispatch_retry_backoff_s: int
    dispatch_deadline_s: int
    rider_presence_ttl_s: int
    rider_available_ttl_s: int

    # Verification
    require_rider_verification: bool

    # Webhooks
    webhook_timeout_s: float

    # Read-only context, not a stored setting: production always enforces rider
    # verification whatever the toggle says, and the console has to be able to
    # say so rather than showing a switch that silently does nothing.
    verification_enforced: bool = True


class PlatformSettingsUpdate(BaseModel):
    """A partial update — only the fields sent are changed."""

    model_config = ConfigDict(extra="forbid")

    hourly_pay_enabled: bool | None = None
    hourly_rate: float | None = Field(default=None, ge=0, le=1_000)

    maps_live: bool | None = None
    # "" means worldwide. Anything else must be a real two-letter code.
    maps_country_code: str | None = None
    maps_bias_lat: float | None = Field(default=None, ge=-90, le=90)
    maps_bias_lng: float | None = Field(default=None, ge=-180, le=180)

    pricing_base_fare: float | None = Field(default=None, ge=0, le=10_000)
    pricing_per_km: float | None = Field(default=None, ge=0, le=10_000)
    pricing_service_fee: float | None = Field(default=None, ge=0, le=10_000)
    pricing_min_fare: float | None = Field(default=None, ge=0, le=10_000)
    # How long a quoted price is held. 0 turns quote locking off; capped at 24h,
    # since a lock far longer than that outlives the pricing it was cut from.
    pricing_quote_ttl_seconds: int | None = Field(default=None, ge=0, le=86_400)

    # 0 disables the cap.
    max_delivery_distance_km: float | None = Field(default=None, ge=0, le=10_000)

    # 0 disables the fatigue cap.
    max_shift_hours: float | None = Field(default=None, ge=0, le=24)
    default_region_rider_cap: int | None = Field(default=None, ge=0, le=1_000_000)
    # 0 disables the dormant-rider sweep. Capped at ten years.
    inactive_rider_max_days: int | None = Field(default=None, ge=0, le=3_650)

    # Escrow. 0 on either disables that half; capped at 30 days, past which a
    # rider waiting on their own money is a supply problem, not a risk control.
    payout_clearing_hours: int | None = Field(default=None, ge=0, le=720)
    dispute_window_hours: int | None = Field(default=None, ge=0, le=720)

    dispatch_offer_timeout_s: int | None = Field(default=None, ge=5, le=300)
    dispatch_offer_grace_s: int | None = Field(default=None, ge=0, le=300)
    # A radius of 0 would match no rider at all, so the floor is above it.
    dispatch_radius_km: float | None = Field(default=None, gt=0, le=500)
    dispatch_radius_max_km: float | None = Field(default=None, gt=0, le=500)
    # A step of 0 would widen forever without ever reaching the max.
    dispatch_radius_step_km: float | None = Field(default=None, gt=0, le=500)
    dispatch_retry_backoff_s: int | None = Field(default=None, ge=0, le=300)
    dispatch_deadline_s: int | None = Field(default=None, ge=10, le=3_600)
    rider_presence_ttl_s: int | None = Field(default=None, ge=5, le=600)
    # The offer-eligibility grace window. Capped at an hour: a window far longer
    # than that dispatches to riders whose last fix is too stale to trust.
    rider_available_ttl_s: int | None = Field(default=None, ge=5, le=3_600)

    require_rider_verification: bool | None = None

    webhook_timeout_s: float | None = Field(default=None, gt=0, le=120)

    @field_validator("maps_country_code")
    @classmethod
    def _check_country(cls, value: str | None) -> str | None:
        return None if value is None else _normalise_country(value)


class PlatformSettingsChange(BaseModel):
    """One field an operator changed, for the console's history list."""

    model_config = ConfigDict(from_attributes=True)

    field: str
    old_value: str
    new_value: str
    #: A fingerprint of the admin key used, not a person — see the audit model.
    actor: str
    created_at: datetime
