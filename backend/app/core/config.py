"""Application configuration loaded from environment variables.

All runtime configuration lives here so that no other module reads ``os.environ``
directly. Inject :func:`get_settings` (cached) wherever configuration is needed.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly-typed application settings (12-factor)."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Application
    app_name: str = "OkadaDrop Delivery"
    environment: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"
    # Public base URL of the marketing site. No trailing slash. Also the
    # fallback for recipient tracking links where no console base domain is
    # configured (see below), which keeps every link already sitting in
    # somebody's text messages working.
    web_base_url: str = "https://okadadrop.com"
    # The domain fleets' consoles and tracking pages hang off, as
    # ``{slug}.{console_base_domain}`` — the same value the web tier reads as
    # CONSOLE_BASE_DOMAIN. Empty means single-domain, which is the deployment
    # as it stands. Set it and a recipient's tracking link carries the fleet's
    # own address rather than ours; see modules/tenants/presentation.py for why
    # that is not cosmetic.
    console_base_domain: str = ""
    # Browser origins allowed to call this API cross-origin. NoDecode: skip
    # pydantic-settings' automatic JSON decode so the comma-separated string
    # form is handled by _split_origins below.
    #
    # **No longer a wildcard.** It defaulted to ``["*"]`` because the console
    # was a static site talking straight to this API from the browser. Slice 8
    # put a Next server in front of it: every console call now goes through a
    # same-origin proxy, so the console needs no CORS grant at all, and the
    # rider app is not a browser. What is left is the marketing site and any
    # local development server.
    #
    # The one genuinely cross-origin read — ``/track/{id}/public``, which a
    # fleet's customer may open from anywhere and a shipper may plot on their
    # own site — sets ``Access-Control-Allow-Origin: *`` on itself, on purpose
    # and with the reasoning at the route. Narrowing here does not touch it.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["https://okadadrop.com", "https://www.okadadrop.com"]
    )

    # Security
    jwt_secret: str = "change-me-in-production-please"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 43_200  # 30 days

    # Rate limiting (per client IP). Enforced only when Redis is configured;
    # fail-open otherwise. Set a limit to 0 to disable that limiter.
    otp_request_limit: int = 5
    otp_request_window_s: int = 600  # 5 code requests / 10 min
    otp_verify_limit: int = 10
    otp_verify_window_s: int = 600  # 10 verify attempts / 10 min
    # Partner API, per key. Set the limit to 0 to disable.
    partner_rate_limit: int = 120
    partner_rate_window_s: int = 60  # 120 requests / minute per API key
    # Developer-portal signup/login, per client IP — brute-force protection.
    developer_auth_limit: int = 10
    developer_auth_window_s: int = 300  # 10 attempts / 5 min
    # "Send me the link again", per client IP. Tighter than the auth limiters
    # because each attempt costs a real email — this is the endpoint someone
    # would point at a stranger's address to mailbomb it.
    email_verify_send_limit: int = 5
    email_verify_send_window_s: int = 900  # 5 sends / 15 min

    # PBKDF2 cost for developer-portal passwords (OWASP's SHA-256 guidance).
    # Raising it is safe: each stored hash records the count it was made with,
    # so existing logins keep verifying. Lowered in the test suite for speed.
    developer_password_iterations: int = 600_000

    # Outbound partner webhooks (delivery status callbacks).
    webhook_timeout_s: float = 10.0     # per POST to the partner's callback URL
    webhook_max_retries: int = 5        # Celery retries on partner downtime

    # Database — async driver
    database_url: str = "postgresql+asyncpg://soma:soma@localhost:5432/soma"

    # Redis — realtime pub/sub, driver geo-index, presence and Celery transport.
    # When unset, the app falls back to the in-process broadcaster (single worker,
    # no dispatch); set it to enable the full pipeline.
    redis_url: str | None = None

    @property
    def celery_broker_url(self) -> str:
        """Celery broker; defaults to the Redis instance (db 1)."""
        base = self.redis_url or "redis://localhost:6379/0"
        return base.rsplit("/", 1)[0] + "/1"

    @property
    def celery_result_backend(self) -> str:
        """Celery result backend; defaults to the Redis instance (db 2)."""
        base = self.redis_url or "redis://localhost:6379/0"
        return base.rsplit("/", 1)[0] + "/2"

    # Dispatch tuning (seconds / kilometres)
    dispatch_offer_timeout_s: int = 20      # how long a rider has to accept an offer
    dispatch_offer_grace_s: int = 30        # offer key outlives the countdown by this much
                                            # so the timeout task always observes it
    dispatch_radius_km: float = 2.0         # initial search radius
    dispatch_radius_max_km: float = 8.0     # widen up to this before giving up
    dispatch_radius_step_km: float = 2.0    # radius increment per re-attempt
    dispatch_retry_backoff_s: int = 8       # wait between re-attempts when widening
    dispatch_deadline_s: int = 180          # give up (EXPIRED) after this long
    rider_presence_ttl_s: int = 15          # a rider is "online" this long after a heartbeat
    rider_available_ttl_s: int = 180        # ...and stays offer-eligible this long after their
                                            # last heartbeat, so a rider who backgrounds the app
                                            # keeps receiving offer pushes (which wake them) for a
                                            # grace window instead of dropping offline in ~15s

    # Demand history → the rider heatmap. Bookings are bucketed by geohash cell
    # and hour-of-week, rebuilt nightly from a rolling window.
    demand_geohash_precision: int = 6       # ~1.2 km x 0.6 km cells
    demand_window_weeks: int = 12           # how much history a rebuild reads
    demand_half_life_days: int = 28         # a booking decays to half weight over this
    demand_unmet_weight: float = 1.5        # deliveries that found no rider count for more —
                                            # they mark exactly where a rider was missing
    demand_min_samples: int = 3             # cells below this are dropped: too few to be a
                                            # pattern, and few enough to be one address

    # Firebase Cloud Messaging (push). Point at a service-account JSON file, or
    # leave unset to disable push (offers/updates still flow over WebSockets).
    fcm_credentials_file: str | None = None

    # Uploaded files (rider verification documents + delivery proof photos).
    # Stored in DigitalOcean Spaces when SPACES_* is configured (the deployed
    # setup), Azure Blob Storage when a connection string is set, otherwise on
    # local disk (dev/tests). Production refuses to start with neither — see
    # app/core/storage.py. In Docker the local root is a mounted volume so
    # uploads survive rebuilds.
    upload_dir: str = "uploads"
    max_upload_bytes: int = 10 * 1024 * 1024  # 10 MB per document
    azure_storage_connection_string: str | None = None
    azure_storage_container: str = "soma-uploads"

    # DigitalOcean Spaces (S3-compatible) — the production store when deployed
    # to DigitalOcean. Endpoint, key and secret must all be set for it to
    # engage; the bucket is created once out-of-band, not by the app. Any other
    # S3-compatible store (AWS S3, MinIO, R2) works through the same settings —
    # only the endpoint changes.
    spaces_endpoint_url: str | None = None  # e.g. https://fra1.digitaloceanspaces.com
    spaces_region: str = "fra1"
    spaces_bucket: str = "okadadrop-uploads"
    spaces_access_key_id: str | None = None
    spaces_secret_access_key: str | None = None

    @property
    def spaces_configured(self) -> bool:
        """True when Spaces has everything it needs to store a file.

        All three matter: an endpoint with no credentials fails on the first
        upload, not at boot, which is exactly the late failure this whole seam
        exists to avoid.
        """
        return bool(
            self.spaces_endpoint_url
            and self.spaces_access_key_id
            and self.spaces_secret_access_key
        )

    # Shared secret for the admin verification endpoints (approve/reject). When
    # unset, those endpoints are unavailable — no accidental open admin in dev.
    admin_api_key: str | None = None

    # Portal email verification. Set to
    # false for dev/testing to treat every portal account as verified: no link
    # to click, and no gate on minting a key or opening a store. Ignored in
    # production — see ``email_verification_enforced``.
    require_email_verification: bool = True
    # How long a verification link stays good. Long enough to survive a signup
    # on a phone that gets read on a laptop that evening; short enough that a
    # forwarded mail from last month is dead.
    email_verification_ttl_hours: int = 24
    # Minimum gap between two "send it again" requests for one account, so a
    # jammed button doesn't put six identical mails in someone's inbox.
    email_verification_resend_cooldown_s: int = 60

    # Rider verification. Set to false for dev/testing to treat every rider as
    # approved: no documents to upload, no admin review, and no 403 on going
    # online. Independent of PROVIDERS_LIVE so you can test against real maps
    # and payments without also standing up a document reviewer. Ignored in
    # production — see ``verification_enforced``.
    require_rider_verification: bool = True

    # Platform-collected payments. Off by default and expected to stay off: the
    # fleet collects its customers' money in its own account, and the moment we
    # take custody of a delivery fare we are back inside Ghana's Payment Systems
    # and Services Act 2019 (Act 987) — the exposure this pivot exists to
    # remove. When false the Paystack charge routes, their webhook and the saved
    # payment-method routes are not registered at all, so there is no code path
    # that can touch a fare. Cash-on-delivery is recorded as a bookkeeping fact
    # for the fleet and moves no money through us.
    feature_platform_payments: bool = False

    # Providers

    # The key that encrypts the provider credentials a fleet lends us (see
    # app/core/secrets.py). Any secret string; it is hashed to a Fernet key.
    # Deliberately separate from the JWT secret: rotating one must not make the
    # other's data unreadable, and leaking one must not hand over the other.
    credentials_key: str | None = None

    providers_live: bool = False

    # Which SMS implementation to build. "arkesel" is the default because
    # Twilio charges ~$0.147 to text a Ghanaian number against Arkesel's
    # ~$0.002 — the difference between losing money on every delivery and not
    # (risk C1). Twilio stays available for non-Ghanaian numbers and failover.
    sms_provider: str = "arkesel"

    arkesel_api_key: str | None = None
    # The alphanumeric name a recipient sees the text from. Max 11 characters,
    # and the networks must approve it — roughly four weeks (risk C3), which is
    # why onboarding starts the application at contract signature and messages
    # fall back to this shared ID meanwhile.
    #
    # **Deliberately not our brand.** This defaulted to "OkadaDrop", which put
    # our name on the sender line of every text a fleet's customer received —
    # the same defect as the message body that said "Your OkadaDrop delivery",
    # and less visible because nobody reads a sender line as copy. A recipient
    # in Accra has no idea who we are and should not learn from a text message
    # they did not ask for.
    #
    # Whatever this is set to must be an ID actually registered with the
    # networks; an unapproved one is rejected with code 1003. Generic on
    # purpose, so a fleet still waiting on its own approval is at worst
    # anonymous rather than advertising somebody else.
    arkesel_sender_id: str = "Delivery"
    # What one text costs us, in minor units of our own currency, for metering
    # and the per-fleet spend cap. Arkesel bills GHS 0.0219-0.031 depending on
    # bundle size; 3 pesewas is the conservative end of that. A setting rather
    # than a constant because it is a negotiated rate that will move.
    sms_cost_minor: int = 3

    twilio_account_sid: str | None = None
    twilio_auth_token: str | None = None
    twilio_verify_service_sid: str | None = None
    # Sender number for plain SMS (delivery OTP to recipients), via Twilio
    # Programmable SMS. Distinct from Verify above, which owns its own codes.
    twilio_from_number: str | None = None
    # Twilio Proxy service that backs in-trip masked calling (rider ↔ sender and
    # rider ↔ recipient). Unset → the fake provider (dev/tests); no real calls.
    twilio_proxy_service_sid: str | None = None
    # How long a masked call session may live before Twilio auto-expires it. A
    # backstop only — the trip tears sessions down explicitly on completion — so
    # it is generous enough to cover a long delivery.
    call_session_ttl_s: int = 4 * 60 * 60  # 4 hours

    # Transactional email — portal verification links and seller order alerts.
    # Two backends, tried in that order: Resend if it is keyed, else SMTP if a
    # host is set. Neither (or PROVIDERS_LIVE=false) selects the recording fake,
    # which logs the message instead of delivering it — so dev and the test
    # suite need no mail account at all (app/providers/email/fake.py).
    resend_api_key: str | None = None
    # SMTP fallback, for a deployment that would rather use its own mail server
    # than a third-party API.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = True
    # The From header. On Resend it must be an address on a domain verified
    # there, or every send is rejected. The display name is what a recipient
    # actually reads, so it is part of the value rather than a separate setting.
    email_from: str = "OkadaDrop <no-reply@okadadrop.com>"
    # Where a reply goes. A no-reply From with no Reply-To is a dead end for
    # someone who answers the mail, which people do.
    email_reply_to: str | None = "support@okadadrop.com"

    # Email can go live independently of PROVIDERS_LIVE, the way maps can: real
    # sending needs only a Resend key and a verified domain, so a deployment can
    # send genuine verification links while still on fake SMS and payments.
    # None → follow PROVIDERS_LIVE; true/false override it either way.
    emails_live: bool | None = None

    google_maps_api_key: str | None = None

    # Paid geocoding, used only when the free cascade returns a low-confidence
    # answer. Unset by default and free in practice: LocationIQ allows 5,000
    # requests a day at no cost, which is roughly 2,500 deliveries — far past
    # anything this product will see before it is profitable.
    locationiq_api_key: str | None = None

    # A resolver for GhanaPostGPS digital addresses (GA-183-9812), which is the
    # addressing scheme Ghanaians actually use and which neither Google nor
    # Photon understands. There is **no official public API** — only
    # reverse-engineered and community resolvers — so nothing is wired in by
    # default: a deployment points this at a resolver it has chosen and trusts,
    # or the step is skipped. We support the format; we do not put somebody
    # else's unofficial endpoint on our critical path.
    ghanapost_resolver_url: str | None = None

    # Maps can go live independently of PROVIDERS_LIVE: real geocoding costs
    # nothing (Photon + OSRM need no account), so dev can search real addresses
    # without also standing up live SMS and payments. None → follow
    # PROVIDERS_LIVE; true/false override it either way.
    maps_live: bool | None = None

    # Place-search scope — an ISO 3166-1 alpha-2 country code (e.g. "gh") that
    # restricts autocomplete to that country. Unset means worldwide search, so
    # the app can be tested from anywhere; set MAPS_COUNTRY_CODE=gh to lock
    # search back to Ghana for launch.
    maps_country_code: str | None = None

    # Optional centre that biases search toward nearby results. Both must be set
    # to take effect; unset ranks results without a geographic preference.
    # Accra is 5.6037,-0.1870.
    maps_bias_lat: float | None = None
    maps_bias_lng: float | None = None

    paystack_base_url: str = "https://api.paystack.co"
    paystack_secret_key: str | None = None

    # Pricing (GH₵)
    pricing_base_fare: float = 10.0
    pricing_per_km: float = 1.94
    pricing_service_fee: float = 2.0
    pricing_min_fare: float = 12.0

    # Quote locking. A quote is issued as a signed, time-boxed token that carries
    # the fare; booking with that token is charged exactly the quoted price,
    # regardless of any rate-card change in between (see
    # app/modules/pricing/quote_lock.py). This is how a store can quote a
    # customer today and have that number hold, even once pricing goes dynamic.
    # The lock holds for this window; past it the fare is simply re-priced at the
    # current rate (a stale quote isn't refused). Signed with jwt_secret.
    # Operator-tunable from the admin console (0 disables locking) — this value
    # only seeds a tenant's settings row the first time it is created.
    pricing_quote_ttl_seconds: int = 900  # 15 minutes

    # Delivery constraints. A single delivery is carried end-to-end by one rider,
    # so a route beyond this is refused at booking — the sender is asked to split
    # it or use a different service. Sized for intra-city okada runs (cross-Accra
    # is well under this); it exists to stop inter-city distances no one rider
    # should take. Set to 0 to disable the cap.
    max_delivery_distance_km: float = 30.0

    # Service areas (regions). Riders pick a region at signup and each region
    # caps how many riders it will take, so supply stays balanced against demand
    # while we roll out city by city. A region may override this with its own cap;
    # this is the fallback when it doesn't.
    default_region_rider_cap: int = 50

    # Launch rider compensation. While bootstrapping supply we pay riders a flat
    # hourly wage for time on shift rather than a cut of each fare; new riders
    # onboard in HOURLY mode when this is on, and an operator flips them to
    # per-delivery from the admin console once the market can sustain it.
    launch_hourly_pay: bool = True
    launch_hourly_rate: float = 15.0  # GH₵ per hour on shift
    # Fatigue cap: the most a rider may be clocked on within any rolling 24h.
    # A rider can't clock in once they've hit it, a single shift's wages are
    # capped at it, and the app uses it to auto–clock-out. Set to 0 to disable.
    max_shift_hours: float = 8.0

    # Dormant-rider cleanup. A rider who hasn't come online for this many days is
    # moved to the waitlist by a nightly sweep — their region spot is freed for an
    # active rider (a region only takes so many), and they're blocked from going
    # online until they re-join a region. Not a ban: re-joining takes the next
    # open spot and clears the flag. Measured from the rider's last time online
    # (or sign-up, if never online). Set to 0 to disable the sweep.
    inactive_rider_max_days: int = 30

    # Dispute escrow. A completed fare is the rider's provisionally: it becomes
    # withdrawable only once this many hours have passed since delivery, and a
    # dispute filed in the meantime freezes it until an operator closes the case.
    # The window is what makes the hold mean anything — payouts are instant
    # Paystack transfers, so without a clearing period a rider can cash out
    # before the sender has opened the box.
    payout_clearing_hours: int = 24
    # How long a sender has to dispute a completed delivery. Keep at or below
    # payout_clearing_hours: a dispute filed after the fare has cleared can still
    # be upheld, but the money to refund from may already be gone. Set to 0 to
    # allow disputes indefinitely.
    dispute_window_hours: int = 24

    @field_validator("maps_country_code", mode="before")
    @classmethod
    def _normalise_country_code(cls, value: object) -> object:
        """Lower-case the code and treat an empty string as "no restriction"."""
        if isinstance(value, str):
            return value.strip().lower() or None
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Accept a comma-separated string from the environment."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def _escrow_window_fits_clearing(self) -> Settings:
        """Refuse to boot on a filing window that outruns the clearing period.

        These seed the platform-settings row, and a row seeded with the two out
        of order accepts disputes against fares that have already been paid out.
        The console enforces the same rule on every later edit; this catches the
        deployment that starts out wrong. A clearing period of 0 turns holding
        off deliberately and is left alone.
        """
        if 0 < self.payout_clearing_hours < self.dispute_window_hours:
            raise ValueError(
                "DISPUTE_WINDOW_HOURS cannot exceed PAYOUT_CLEARING_HOURS — a "
                "delivery would be disputable after its fare had been paid out."
            )
        return self

    @property
    def sync_database_url(self) -> str:
        """Synchronous URL for Alembic migrations (strips the async driver marker)."""
        return self.database_url.replace("+asyncpg", "").replace("+aiosqlite", "")

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def maps_provider_live(self) -> bool:
        """Whether to hit a real geocoder, or the canned dev provider."""
        return self.providers_live if self.maps_live is None else self.maps_live

    @property
    def maps_search_bias(self) -> tuple[float, float] | None:
        """The (lat, lng) search bias centre, or None when either half is unset."""
        if self.maps_bias_lat is None or self.maps_bias_lng is None:
            return None
        return (self.maps_bias_lat, self.maps_bias_lng)

    @property
    def email_provider_live(self) -> bool:
        """Whether to hand mail to Resend, or to the recording fake."""
        return self.providers_live if self.emails_live is None else self.emails_live

    @property
    def email_verification_enforced(self) -> bool:
        """Whether a portal account must confirm its address before it can mint
        an API key or open a store.

        Production always enforces it, whatever ``REQUIRE_EMAIL_VERIFICATION``
        says — a testing convenience must not be able to ship live API
        credentials, or a public storefront, to an address nobody has proved
        they can read.
        """
        return self.require_email_verification or self.is_production

    @property
    def verification_enforced(self) -> bool:
        """Whether riders must be verified before going online.

        Production always enforces it, whatever ``REQUIRE_RIDER_VERIFICATION``
        says — a testing convenience must not be able to ship unverified riders.
        """
        return self.require_rider_verification or self.is_production


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance (one read of the environment per process)."""
    return Settings()
