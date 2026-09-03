"""One fleet's settings — the runtime-tunable operations knobs it owns.

Was a singleton under a fixed id, back when there was one operator. Now one row
per tenant: each fleet sets its own rate card, dispatch tuning and verification
policy, and a change takes effect for that fleet on the next request without a
redeploy. ``UNIQUE (tenant_id)`` is what makes "one row per fleet" a fact the
database enforces rather than a habit the code keeps.

We do not set a price a Ghanaian customer pays — the fleet does, here.

Every column here mirrors a field on :class:`~app.core.config.Settings`. The
environment variable seeds the column the first time the row is created and is
ignored from then on — the row is the source of truth, and the admin console
owns it. :mod:`app.modules.tenant_settings.runtime` is what makes that true for the
rest of the app: it overlays these columns onto the config object every request.
"""
from __future__ import annotations

from sqlalchemy import Boolean, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.core.tenancy import TenantScoped


class TenantSettings(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tenant_settings"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_tenant_settings_tenant"),
    )

    # --- Launch incentive -------------------------------------------------
    # While on, riders are paid a flat hourly wage for time on shift (so they
    # still earn when there aren't deliveries to take). Turned off once sender
    # demand can sustain per-delivery pay.
    hourly_pay_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    hourly_rate: Mapped[float] = mapped_column(Float, default=15.0, nullable=False)

    # --- Maps / location search -------------------------------------------
    # Whether to hit a real geocoder rather than the canned dev provider.
    maps_live: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # ISO 3166-1 alpha-2 that place search is confined to. Empty = worldwide,
    # which is what lets the app be used outside the launch market.
    maps_country_code: Mapped[str] = mapped_column(
        String(2), default="", server_default="", nullable=False
    )
    # Optional centre that ranks nearby results higher. NULL on either half
    # means no geographic preference at all.
    maps_bias_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    maps_bias_lng: Mapped[float | None] = mapped_column(Float, nullable=True)

    # --- Provider credentials, encrypted at rest --------------------------
    # A fleet on the cheap tier brings its own aggregator and maps accounts —
    # that is what makes the tier cheap, and it means these columns hold *other
    # companies'* API keys. They are stored as Fernet ciphertext (see
    # app/core/secrets.py) so a dump of this table is not a working set of
    # credentials for a dozen Ghanaian couriers.
    #
    # Deliberately absent from SETTINGS_FIELD_BY_COLUMN below: that mechanism
    # overlays stored values onto a shared Settings object, and a decrypted
    # secret must never live there or be reachable from GET /fleet/settings.
    # They are read through TenantCredentials, at the point of use, instead.
    sms_provider: Mapped[str] = mapped_column(
        String(20), default="", server_default="", nullable=False
    )
    sms_api_key_encrypted: Mapped[str] = mapped_column(
        Text, default="", server_default="", nullable=False
    )
    maps_api_key_encrypted: Mapped[str] = mapped_column(
        Text, default="", server_default="", nullable=False
    )
    locationiq_api_key_encrypted: Mapped[str] = mapped_column(
        Text, default="", server_default="", nullable=False
    )
    # Not a credential, so not encrypted — but per-tenant, because there is no
    # official GhanaPostGPS API and a fleet may have a resolver we do not.
    ghanapost_resolver_url: Mapped[str] = mapped_column(
        String(500), default="", server_default="", nullable=False
    )

    # --- Pricing (GH₵) ----------------------------------------------------
    pricing_base_fare: Mapped[float] = mapped_column(Float, default=10.0, nullable=False)
    pricing_per_km: Mapped[float] = mapped_column(Float, default=1.94, nullable=False)
    pricing_service_fee: Mapped[float] = mapped_column(Float, default=2.0, nullable=False)
    pricing_min_fare: Mapped[float] = mapped_column(Float, default=12.0, nullable=False)
    # How long a quote's price is locked in for the customer who was shown it.
    # This is the window during which a rate change here (or later, surge) can't
    # move a number already quoted — so it belongs next to the rate card the
    # operator tunes. 0 turns locking off (every booking re-prices at the current
    # rate). See app/modules/pricing/quote_lock.py.
    pricing_quote_ttl_seconds: Mapped[int] = mapped_column(
        Integer, default=900, nullable=False
    )

    # --- Delivery constraints ---------------------------------------------
    # A route beyond this is refused at booking. 0 disables the cap.
    max_delivery_distance_km: Mapped[float] = mapped_column(
        Float, default=30.0, nullable=False
    )

    # --- Riders -----------------------------------------------------------
    # Fatigue cap: the most a rider may be clocked on within any rolling 24h.
    # 0 disables it.
    max_shift_hours: Mapped[float] = mapped_column(Float, default=8.0, nullable=False)
    # The cap a region falls back to when it has no override of its own.
    default_region_rider_cap: Mapped[int] = mapped_column(
        Integer, default=50, nullable=False
    )
    # Dormant-rider cleanup: a rider who hasn't come online for this many days is
    # moved to the waitlist by the nightly sweep, freeing their region spot.
    # 0 disables it.
    inactive_rider_max_days: Mapped[int] = mapped_column(
        Integer, default=30, nullable=False
    )

    # --- Dispute escrow (hours) -------------------------------------------
    # How long a completed fare sits before the rider can withdraw it, and how
    # long the sender has to dispute. Keep the window at or below the clearing
    # period so every disputable fare is still on the platform when it's
    # disputed. 0 on either disables that half.
    payout_clearing_hours: Mapped[int] = mapped_column(
        Integer, default=24, nullable=False
    )
    dispute_window_hours: Mapped[int] = mapped_column(
        Integer, default=24, nullable=False
    )

    # --- Dispatch tuning (seconds / kilometres) ---------------------------
    dispatch_offer_timeout_s: Mapped[int] = mapped_column(
        Integer, default=20, nullable=False
    )
    # The offer key outlives the countdown by this much so the timeout task
    # always observes it.
    dispatch_offer_grace_s: Mapped[int] = mapped_column(
        Integer, default=30, nullable=False
    )
    dispatch_radius_km: Mapped[float] = mapped_column(Float, default=2.0, nullable=False)
    dispatch_radius_max_km: Mapped[float] = mapped_column(
        Float, default=8.0, nullable=False
    )
    dispatch_radius_step_km: Mapped[float] = mapped_column(
        Float, default=2.0, nullable=False
    )
    dispatch_retry_backoff_s: Mapped[int] = mapped_column(
        Integer, default=8, nullable=False
    )
    dispatch_deadline_s: Mapped[int] = mapped_column(
        Integer, default=180, nullable=False
    )
    rider_presence_ttl_s: Mapped[int] = mapped_column(
        Integer, default=15, nullable=False
    )
    # How long a rider stays offer-eligible after their last heartbeat. Outlives
    # the live presence TTL so a rider who backgrounds the app keeps receiving
    # offer pushes for a grace window instead of dropping offline in seconds.
    rider_available_ttl_s: Mapped[int] = mapped_column(
        Integer, default=180, nullable=False
    )

    # --- Verification -----------------------------------------------------
    # False treats every rider as approved. Ignored in production, which always
    # enforces verification — see ``Settings.verification_enforced``.
    require_rider_verification: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    # --- Outbound partner webhooks ----------------------------------------
    # Per POST to a partner's callback URL. The *retry count* deliberately
    # stays in config: Celery binds it as a decorator argument at import, so a
    # stored value would not take effect until a worker restart.
    webhook_timeout_s: Mapped[float] = mapped_column(
        Float, default=10.0, nullable=False
    )


class TenantSettingsAudit(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One row per field an operator changed.

    These knobs move real money and relax real safety limits, and unlike a
    config change there is no commit, no review and no diff to look back at. The
    log is the only way to answer "who lowered the fare on Tuesday?".

    ``actor`` is a fingerprint of the admin key used, not a person: the console
    authenticates with one shared secret today, so claiming to know who acted
    would be a fiction. It still separates two keys, and becomes a real identity
    the day per-operator admin accounts exist.
    """

    __tablename__ = "tenant_settings_audit"

    field: Mapped[str] = mapped_column(String(64), nullable=False)
    # Rendered values, so one column holds booleans, numbers and codes alike and
    # the log stays readable years after a knob is renamed or retired.
    old_value: Mapped[str] = mapped_column(String(64), nullable=False)
    new_value: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")


#: Every tunable column, mapped to the :class:`Settings` field it overrides.
#: Driving seeding, overlaying and the update allow-list off one table keeps the
#: three from drifting apart as knobs are added.
SETTINGS_FIELD_BY_COLUMN: dict[str, str] = {
    "hourly_pay_enabled": "launch_hourly_pay",
    "hourly_rate": "launch_hourly_rate",
    "maps_live": "maps_live",
    "maps_country_code": "maps_country_code",
    "maps_bias_lat": "maps_bias_lat",
    "maps_bias_lng": "maps_bias_lng",
    "pricing_base_fare": "pricing_base_fare",
    "pricing_per_km": "pricing_per_km",
    "pricing_service_fee": "pricing_service_fee",
    "pricing_min_fare": "pricing_min_fare",
    "pricing_quote_ttl_seconds": "pricing_quote_ttl_seconds",
    "max_delivery_distance_km": "max_delivery_distance_km",
    "max_shift_hours": "max_shift_hours",
    "default_region_rider_cap": "default_region_rider_cap",
    "inactive_rider_max_days": "inactive_rider_max_days",
    "payout_clearing_hours": "payout_clearing_hours",
    "dispute_window_hours": "dispute_window_hours",
    "dispatch_offer_timeout_s": "dispatch_offer_timeout_s",
    "dispatch_offer_grace_s": "dispatch_offer_grace_s",
    "dispatch_radius_km": "dispatch_radius_km",
    "dispatch_radius_max_km": "dispatch_radius_max_km",
    "dispatch_radius_step_km": "dispatch_radius_step_km",
    "dispatch_retry_backoff_s": "dispatch_retry_backoff_s",
    "dispatch_deadline_s": "dispatch_deadline_s",
    "rider_presence_ttl_s": "rider_presence_ttl_s",
    "rider_available_ttl_s": "rider_available_ttl_s",
    "require_rider_verification": "require_rider_verification",
    "webhook_timeout_s": "webhook_timeout_s",
}

#: The credential columns, which are handled outside the overlay above.
#: Named here so the schema, the settings API and the migration all agree on
#: which columns hold ciphertext — and so a reviewer adding a knob can see at a
#: glance which list it belongs in.
ENCRYPTED_COLUMNS: tuple[str, ...] = (
    "sms_api_key_encrypted",
    "maps_api_key_encrypted",
    "locationiq_api_key_encrypted",
)

#: Columns whose stored form is a *resolved* value rather than the raw config
#: field, so seeding reads somewhere else than the overlay writes.
#: ``maps_live`` is tri-state in config (None = follow PROVIDERS_LIVE) but a
#: plain switch once an operator owns it, so it seeds from the resolved property.
SEED_SOURCE_BY_COLUMN: dict[str, str] = {"maps_live": "maps_provider_live"}
