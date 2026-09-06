"""Signed, self-contained fare quotes — the mechanism that makes a price hold.

A quote is handed to the client as an opaque token that *carries its own fare*,
HMAC-signed with the app secret and stamped with an expiry. Presenting that token
at booking lets the server charge exactly the quoted price without recomputing it
— so a rate-card change (an operator edit today, dynamic/surge pricing later)
between quote and booking can't move the number the customer was shown.

Why a signed token and not a stored quote row:

- **Stateless.** The price lives inside the token, so any process — the API, a
  Celery worker — can verify it with only the secret. No quote table, no lookup,
  no cleanup of expired rows.
- **Tamper-proof.** The client holds the token but cannot alter the fare: any
  edit breaks the signature.
- **Route-bound.** The signed payload includes the quoted distance, so a cheap
  short-route quote cannot be replayed to underpay a longer trip.

The token is ``base64url(payload_json).base64url(hmac_sha256(payload_json))`` —
JWT-shaped but deliberately tiny and self-owned, with no dependency on the auth
library. ``encode``/``decode`` are pure functions of their inputs and the secret,
which keeps the fare maths in :class:`~app.modules.pricing.service.PricingService`
untouched and this module trivially unit-testable.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime

from app.core.tenancy import active_tenant_id
from app.modules.pricing.schemas import FareBreakdown

# Bump if the payload shape ever changes; a token minted under an older version
# then fails to decode instead of being silently misread.
#
# 2: added ``tid``. A version-1 token carries no tenant, and a quote whose fleet
# cannot be established is one we will not honour — it re-quotes rather than
# books at a price from a rate card that may not be the caller's.
_VERSION = 2

# Road distance can wobble by a few metres between the quote call and the booking
# call (a live provider need not return byte-identical numbers). The lock honours
# the token's fare as long as the booking route is within this of the quoted
# distance — enough to absorb that jitter, far too tight to smuggle a materially
# longer trip in under a shorter route's price.
_DISTANCE_TOLERANCE_KM = 0.1


class QuoteLockError(Exception):
    """A quote token could not be honoured — malformed, tampered, or for a
    different route. Carries a client-safe ``reason`` the caller turns into an
    API error."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


class QuoteExpiredError(QuoteLockError):
    """The token was valid but its lock window has passed.

    Kept distinct from its parent so the caller can treat a merely *stale* quote
    differently from a broken or wrong one — a booking re-prices it at the
    current rate rather than refusing it (see
    :meth:`~app.modules.pricing.service.PricingService.price_for_booking`)."""


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def _sign(payload_b64: str, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256)
    return _b64encode(digest.digest())


def encode_quote(
    breakdown: FareBreakdown,
    *,
    quote_id: str,
    issued_at: datetime,
    expires_at: datetime,
    secret: str,
) -> str:
    """Serialise a fare + its lock metadata into a signed token."""
    payload = {
        "v": _VERSION,
        "qid": quote_id,
        # The fleet this price was quoted for, inside the signature. Rate cards
        # are per tenant, so without it a token minted against a cheap fleet's
        # card could be redeemed against an expensive one — the fare is signed,
        # but nothing would say *whose* fare it was (risk D6).
        "tid": str(active_tenant_id()),
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
        "fare": breakdown.model_dump(),
    }
    payload_b64 = _b64encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    return f"{payload_b64}.{_sign(payload_b64, secret)}"


def decode_quote(
    token: str,
    *,
    distance_km: float,
    secret: str,
    now: datetime | None = None,
) -> FareBreakdown:
    """Verify a token and return its locked fare, or raise :class:`QuoteLockError`.

    Checks, in order: structure, signature (constant-time), version, tenant,
    expiry, and that ``distance_km`` matches the quoted route. Only a token that clears all of
    them yields a fare — every failure is a reason to make the client re-quote
    rather than book at a price it was never actually shown.
    """
    now = now or datetime.now(UTC)
    try:
        payload_b64, signature = token.split(".", 1)
    except (ValueError, AttributeError):
        raise QuoteLockError("This quote is not valid. Please request a new one.") from None

    expected = _sign(payload_b64, secret)
    if not hmac.compare_digest(expected, signature):
        raise QuoteLockError("This quote could not be verified. Please request a new one.")

    try:
        payload = json.loads(_b64decode(payload_b64))
    except (ValueError, json.JSONDecodeError):
        raise QuoteLockError("This quote is not valid. Please request a new one.") from None

    if payload.get("v") != _VERSION:
        raise QuoteLockError("This quote is no longer valid. Please request a new one.")

    # Deliberately indistinguishable from any other invalid token: a caller
    # presenting another fleet's quote learns nothing about whether it existed.
    if payload.get("tid") != str(active_tenant_id()):
        raise QuoteLockError("This quote is not valid. Please request a new one.")

    if now.timestamp() > payload["exp"]:
        raise QuoteExpiredError("This quote has expired.")

    fare = FareBreakdown.model_validate(payload["fare"])
    if abs(fare.distance_km - round(distance_km, 2)) > _DISTANCE_TOLERANCE_KM:
        raise QuoteLockError(
            "The route changed since this quote was given. Please request a new one."
        )
    return fare
